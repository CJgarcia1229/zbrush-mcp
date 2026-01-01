"""Local stdio MCP for ZBrush on Windows or Linux with Wine."""

import time
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP, Image
from pydantic import Field, FiniteFloat

from blender_link import blender_status, pull_from_blender, send_to_blender
from catalog import danger, groups, sliders, switches
from client import ROOT, call, read, transaction
from paths import path_for

mcp = FastMCP(
    "zbrush",
    instructions="Start with scene and inventory. Edits require the active ID. Run one operation at a time while the artist is outside ZBrush. Never take desktop input or focus. Check outcomes before retrying.",
)
Byte = Annotated[int, Field(ge=0, le=255)]
RGB = tuple[Byte, Byte, Byte]
Name = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_ -]{0,38}$")]


@mcp.tool()
def status() -> dict:
    """Check heartbeat and outstanding work without contacting the UI."""
    if not (ROOT / "alive.json").exists():
        return dict(connected=False, reason="Load bridge.py in ZBrush")
    a = read("alive.json")
    age = round(time.time() - a["time"], 2)
    return dict(
        connected=abs(age) < 10,
        heartbeat_age=age,
        pid=a["pid"],
        pending=[f for f in ["request.json", "running.json"] if (ROOT / f).exists()],
    )


@mcp.tool()
def scene() -> dict:
    """Read active tool, subtool ID, name, subdivision, solo and texture state."""
    return call("scene")


@mcp.tool()
def inventory() -> dict:
    """Read all subtool IDs, folders and visibility without switching. Only active name is available."""
    return call("inventory")


@mcp.tool()
def scan_names(expected_id: int) -> dict:
    """Temporarily select each subtool to collect names, then restore selection. Can expand folders."""
    return call("scan", expected_id=expected_id)


@mcp.tool()
def mesh_info() -> dict:
    """Read counts, bounds, UV bounds, subdivision limit, brush and view transform."""
    return call("mesh")


@mcp.tool()
def inspect_controls(
    paths: Annotated[list[str], Field(min_length=1, max_length=64)],
) -> dict:
    """Inspect only supported palette commands, sliders and switches. Other paths return null."""
    return call("inspect", paths=paths)


@mcp.tool()
def select_subtool(expected_id: int, target: int) -> dict:
    """Select target by unique subtool ID. expected_id is the current selection."""
    return call("select", expected_id=expected_id, target=target)


@mcp.tool()
def visibility(
    expected_id: int,
    targets: Annotated[list[int], Field(min_length=1, max_length=512)],
    visible: bool,
) -> dict:
    """Set subtool eyes by ID, preserving other flags. Folder eyes and Solo also affect display."""
    return call("eyes", **locals())


@mcp.tool()
def rename_root(expected_id: int, name: Name) -> dict:
    """Rename the first subtool only. Requires index zero selected."""
    return call("rename_root", **locals())


def register(op, base, keys):
    choices = keys.split("|")

    def invoke(
        expected_id: int, action: Literal[tuple(choices)], confirm: bool = False
    ) -> dict:
        return call(op, expected_id=expected_id, action=action, confirm=confirm)

    desc = f"Apply {base} command to the current selection. "
    risky = sorted(danger.intersection(choices))
    if risky:
        desc += "Explicit confirm required for " + ", ".join(risky) + ". "
    if op == "subtool_action":
        desc += "Copy and Paste use ZBrush's internal subtool clipboard."
    mcp.tool(name=op, description=desc)(invoke)


for op, (base, keys) in groups.items():
    register(op, base, keys)


@mcp.tool()
def set_switch(expected_id: int, path: Literal[tuple(switches)], enabled: bool) -> dict:
    """Set display, symmetry, mask, texture or paint channels to a known state."""
    return call("switch", **locals())


@mcp.tool()
def set_slider(
    expected_id: int, path: Literal[tuple(sliders)], value: FiniteFloat
) -> dict:
    """Set brush, subdivision, map size, position, dimensions or deformation. Deformations apply immediately."""
    return call("slider", **locals())


@mcp.tool()
def set_color(expected_id: int, rgb: RGB) -> dict:
    """Set main drawing color in 8-bit RGB."""
    return call("color", **locals())


@mcp.tool()
def fill_polypaint(
    expected_id: int,
    rgb: RGB,
    confirm: bool,
    intensity: Annotated[int, Field(ge=1, le=100)] = 100,
) -> dict:
    """Fill unmasked surface with RGB. Turns off palette texture and changes paint settings. Hide texture to see paint."""
    return call("fill", **locals())


@mcp.tool()
def set_view(
    expected_id: int,
    values: Annotated[list[FiniteFloat], Field(min_length=9, max_length=9)],
) -> dict:
    """Apply nine mesh_info transform values, XYZ position, scale, rotation in degrees."""
    if min(values[3:6]) <= 0:
        raise ValueError("Scale must be positive")
    return call("transform", **locals())


@mcp.tool()
def canvas_stroke(
    expected_id: int,
    points: Annotated[
        list[tuple[FiniteFloat, FiniteFloat]], Field(min_length=1, max_length=8)
    ],
    confirm: bool,
    smooth: bool = False,
) -> dict:
    """Use smooth=true for internal Shift smoothing. Apply active brush at 1-8 canvas coordinates. Verify framing, channels, Edit mode and brush first."""
    return call("stroke", **locals())


@mcp.tool()
def import_subtool(
    expected_id: int, path: str, source_index: Annotated[int, Field(ge=0)] = 0
) -> dict:
    """Append one OBJ or one indexed ZTL subtool. Leaves source in tool palette and replaces internal copy buffer."""
    f, win = path_for(path, [".obj", ".ztl"])
    if f.suffix.lower() == ".obj" and source_index:
        raise ValueError("OBJ has only index 0")
    return call("append", expected_id=expected_id, file=win, source_index=source_index)


@mcp.tool()
def export_subtool(expected_id: int, path: str) -> dict:
    """Write active mesh as OBJ or extract one native ZTL via a temporary tool. ZTL replaces internal copy buffer."""
    return output(expected_id, path, {".obj": "obj", ".ztl": "export_one"})


@mcp.tool()
def save_as(expected_id: int, path: str, confirm: bool) -> dict:
    """Save entire project as new ZPR or whole tool as ZTL. Changes save target and may rename tool."""
    if not confirm:
        raise ValueError("Confirm Save As")
    return output(expected_id, path, {".ztl": "ztl", ".zpr": "zpr"})


def output(uid, path, formats):
    f, win = path_for(path, formats, True)
    result = call(formats[f.suffix.lower()], expected_id=uid, file=win, timeout=240)
    return dict(active=result, path=str(f), bytes=f.stat().st_size)


@mcp.tool()
def export_texture(expected_id: int, path: str) -> dict:
    """Clone assigned map into palette and export to a new PNG, BMP or TIFF."""
    return output(
        expected_id, path, dict.fromkeys([".png", ".bmp", ".tif"], "export_texture")
    )


@mcp.tool()
def assign_texture(
    expected_id: int, name: Name, confirm: bool, path: str | None = None
) -> dict:
    """Assign existing palette name, or import a new image whose unique filename stem equals name. Uses native texture picker."""
    if not confirm:
        raise ValueError("Confirm texture change")
    file = None
    if path:
        f, file = path_for(path, [".png", ".bmp", ".jpg", ".tif", ".psd"])
        if f.stem != name:
            raise ValueError("name must match filename stem")
    with transaction() as send:
        send("texture_start", expected_id=expected_id, name=name, file=file)
        time.sleep(0.45)
        return send("texture_finish", expected_id=expected_id, name=name)


@mcp.tool()
def viewport(
    width: Annotated[int, Field(ge=480, le=1920)] = 1280,
    source: Literal["canvas", "window"] = "canvas",
) -> Image:
    """Requires ZBMCP_ALLOW_VIEWPORT=1. Get the current ZBrush document as JPEG.
    Use window only for UI inspection. It includes palettes and can show stale pixels.
    """
    from window import capture

    return Image(data=capture(width, source), format="jpeg")


mcp.tool()(blender_status)
mcp.tool()(send_to_blender)
mcp.tool()(pull_from_blender)


if __name__ == "__main__":
    mcp.run()
