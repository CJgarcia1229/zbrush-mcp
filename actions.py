"""Runs only on the ZBrush UI thread. Do not cache scene indices."""

import runpy
from pathlib import Path

from zbrush import commands as z

catalog = runpy.run_path(str(Path(__file__).with_name("catalog.py")))
ST = "Tool:SubTool:"
TM = "Tool:Texture Map:"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(path):
    require(
        z.exists(path) and z.is_enabled(path), "Unavailable in current state: " + path
    )


def press(path):
    check(path)
    z.press(path)


def toggle(path, value):
    check(path)
    if path == TM + "Transparent":
        z.set(path, int(value))
    if bool(z.get(path)) != value:
        (z.press if value else z.un_press)(path)
    require(bool(z.get(path)) == value, "Switch did not change: " + path)


# The SDK returns normalized ranges for these controls but set/get use UI units.
def limits(path):
    ui_ranges = {
        "Draw:Rgb Intensity": (0, 100),
        "Draw:Z Intensity": (1, 100),
        "Draw:Focal Shift": (-100, 100),
        "Tool:Deformation:Polish": (0, 100),
        "Tool:Deformation:Inflate": (-100, 100),
    }
    return ui_ranges[path] if path in ui_ranges else (z.get_min(path), z.get_max(path))


def inspect(path):
    if not z.exists(path):
        return None
    return dict(
        title=z.get_title(path),
        description=z.get_info(path),
        limits=limits(path) if path in catalog["sliders"] else None,
        enabled=z.is_enabled(path),
        value=z.get(path),
        id=z.get_id(path),
    )


def name():
    return z.get_title("Tool:Item Info").rstrip(".")


def state():
    return dict(
        tool=z.get_active_tool_index(),
        count=z.get_subtool_count(),
        index=z.get_active_subtool_index(),
        id=z.get_subtool_id(),
        name=name(),
        sdiv=z.get("Tool:Geometry:SDiv"),
        colorize=bool(z.get("Tool:Polypaint:Colorize")),
        map=z.get_title(TM + "TextureMap"),
        texture_on=bool(z.get(TM + "Texture On")),
        solo=bool(z.get("Transform:Solo")),
    )


def index(uid):
    matches = [
        i for i in range(z.get_subtool_count()) if z.get_subtool_id(-1, i) == uid
    ]
    require(len(matches) == 1, "Subtool ID missing or ambiguous. Refresh inventory.")
    return matches[0]


def select(uid):
    z.select_subtool(index(uid))
    require(z.get_subtool_id() == uid, "Selection failed")


def restore(s):
    if z.get_active_tool_index() != s["tool"]:
        z.select_tool(s["tool"])
    require(z.get_active_tool_index() == s["tool"], "Could not return to original tool")
    if z.get_subtool_id() != s["id"]:
        select(s["id"])


def inventory(s, scan):
    rows = []
    try:
        for i in range(s["count"]):
            uid = z.get_subtool_id(-1, i)
            flags = z.get_subtool_status(i)
            folder = z.get_subtool_folder_index(i)
            if scan:
                z.select_subtool(i)
                require(z.get_subtool_id() == uid, "Scan interrupted")
            rows.append(
                dict(
                    index=i,
                    id=uid,
                    name=name() if scan or i == s["index"] else None,
                    eye=bool(flags & 1),
                    flags=flags,
                    folder_index=folder,
                    folder=z.get_subtool_folder_name(i) if folder >= 0 else None,
                )
            )
    finally:
        if scan:
            restore(s)
    return dict(active=s, subtools=rows)


def file_press(path, filename, output=False):
    check(path)
    f = Path(filename)
    require(not f.exists() if output else f.is_file(), "File conflict or missing input")
    require(not z.get_next_filename(), "ZBrush already has a pending filename")
    z.set_next_filename(filename)
    try:
        z.press(path)
    finally:
        if z.has_next_filename():
            z.set_next_filename("")
    if output:
        require(
            f.is_file() and f.stat().st_size > 0, "No output written. Inspect ZBrush."
        )


def blank(s):
    press("Tool:PolyMesh3D")
    require(
        z.get_active_tool_index() != s["tool"]
        and name() == "PolyMesh3D"
        and z.get_subtool_count() == 1
        and z.get("Tool:PolyMesh3D"),
        "Could not select blank PolyMesh3D",
    )


def export_one(s, path):
    try:
        press(ST + "Copy")
        blank(s)
        blank_id = z.get_subtool_id()
        press(ST + "Paste")
        copied = z.get_subtool_id()
        require(
            z.get_active_tool_index() != s["tool"]
            and z.get_subtool_count() == 2
            and z.get_subtool_id(-1, 0) == blank_id
            and copied != blank_id,
            "Unexpected scratch tool",
        )
        z.press_key("2", lambda: z.press(ST + "Del Other"))
        require(
            z.get_subtool_count() == 1 and z.get_subtool_id() == copied,
            "Extraction failed",
        )
        file_press("Tool:Save As", path, True)
    finally:
        restore(s)


def append(s, path, i):
    try:
        if path.lower().endswith(".ztl"):
            file_press("Tool:Load Tool", path)
        else:
            blank(s)
            file_press("Tool:Import", path)
            require(name() != "PolyMesh3D", "Mesh import failed")
        require(
            z.get_active_tool_index() != s["tool"] and 0 <= i < z.get_subtool_count(),
            "Source tool or index unavailable",
        )
        z.select_subtool(i)
        require(z.get_active_subtool_index() == i, "Source selection failed")
        press(ST + "Copy")
    finally:
        restore(s)
    press(ST + "Paste")
    require(z.get_subtool_count() == s["count"] + 1, "Paste failed")


def blender_source(s):
    return dict(
        tool=s["tool"],
        sdiv=s["sdiv"],
        export=[
            z.get("Tool:Export:" + k)
            for k in ("Scale", "X Offset", "Y Offset", "Z Offset")
        ],
        points=z.query_mesh3d(0),
        bounds=z.query_mesh3d(2, 1),
    )


def remesh(s, p):
    import re

    src = Path(p["file"])
    require(
        re.fullmatch("[a-f0-9]{32}\\.obj", src.name)
        and src.parent
        == Path(__file__).resolve().parent / ".local" / "exchange" / "blender",
        "Invalid mesh",
    )
    dst = src.with_name(src.stem + "_quad.obj")
    require(not dst.exists() and not dst.is_symlink(), "Output exists")
    options = p["settings"]
    target, adaptive = options["target"], options["adaptive"]
    require(0.1 <= target <= 100 and 0 <= adaptive <= 100, "Settings out of range")
    flags = {
        "Adapt": options["adapt"],
        "DetectEdges": options["edges"],
        "FreezeBorder": options["border"],
    }
    require(all(type(v) is bool for v in flags.values()), "Invalid switches")
    geo = "Tool:Geometry:"
    sliders = {"Target Polygons Count": target, "AdaptiveSize": adaptive}
    modes = ["Half", "Same", "Double"]
    switches = ["KeepGroups", "FreezeGroups", "Use Polypaint", *flags]
    saved = {}
    try:
        blank(s)
        file_press("Tool:Import", str(src))
        require(
            z.get_active_tool_index() != s["tool"] and z.get_subtool_count() == 1,
            "Unsafe target",
        )
        for key in [*sliders, *modes, *switches]:
            saved[key] = z.get(geo + key)
        for key in modes + switches:
            # Closed meshes have no free boundary to preserve.
            if key == "FreezeBorder" and not z.is_enabled(geo + key):
                continue
            if bool(saved[key]) != flags.get(key, False):
                toggle(geo + key, flags.get(key, False))
        for key, value in sliders.items():
            z.set(geo + key, value)
            require(abs(z.get(geo + key) - value) < 0.01, "Slider mismatch: " + key)
        before = (z.query_mesh3d(0), z.query_mesh3d(1), z.query_mesh3d(2, 1))
        press(geo + "ZRemesher")
        after = (z.query_mesh3d(0), z.query_mesh3d(1), z.query_mesh3d(2, 1))
        require(before != after, "No mesh change detected")
        file_press("Tool:Export", str(dst), True)
        return z.query_mesh3d(1)
    finally:
        try:
            for key in [*sliders, *switches, *modes]:
                path = geo + key
                if key in saved and z.get(path) != saved[key]:
                    if key in sliders:
                        z.set(path, saved[key])
                    else:
                        toggle(path, bool(saved[key]))
        finally:
            restore(s)


def dispatch(op, p):
    if op == "install_buttons":
        return runpy.run_path(str(Path(__file__).with_name("zbrush_buttons.py")))[
            "install"
        ]()
    if p.get("file"):
        root = Path(__file__).resolve().parent / ".local" / "exchange"
        require(
            root.resolve() == root and Path(p["file"]).resolve().is_relative_to(root),
            "Use the dedicated exchange folder",
        )
    if op == "canvas":
        require(Path(p["file"]).suffix == ".psd", "Expected a PSD")
        z.update(redraw_ui=True)
        file_press("Document:Export", p["file"], output=True)
        return True
    if op == "inspect":
        allowed = set(catalog["sliders"] + catalog["switches"])
        for palette, labels in catalog["groups"].values():
            allowed.update(palette + ":" + label for label in labels.split("|"))
        return {k: inspect(k) if k in allowed else None for k in p["paths"]}
    s = state()
    if op == "scene":
        return s
    if op == "inventory":
        return inventory(s, False)
    if op == "mesh":
        return dict(
            active=s,
            points=z.query_mesh3d(0),
            faces=z.query_mesh3d(1),
            bounds=z.query_mesh3d(2, 1),
            uv_bounds=z.query_mesh3d(3),
            transform=z.get_transform(),
            max_sdiv=z.get_max("Tool:Geometry:SDiv"),
            brush=z.get_title("Brush:Item Info"),
        )
    require(p["expected_id"] == s["id"], "Active subtool changed. Read scene again.")
    if op == "remesh":
        return remesh(s, p)
    if op == "scan":
        return inventory(s, True)
    if op == "select":
        select(p["target"])
    elif op == "eyes":
        ids = [index(uid) for uid in p["targets"]]
        for i in ids:
            flags = z.get_subtool_status(i)
            z.set_subtool_status(i, (flags | 1) if p["visible"] else (flags & ~1))
        z.update(redraw_ui=True)
        return inventory(state(), False)
    elif op in catalog["groups"]:
        base, choices = catalog["groups"][op]
        key = p["action"]
        require(key in choices.split("|"), "Unsupported action")
        require(
            key not in catalog["danger"] or p["confirm"],
            "This action needs confirm=True",
        )
        path = base + ":" + key
        if key == "Polypaint From Texture":
            require(s["texture_on"], "Assign and enable a map first")
        if key in ("Delete", "MergeDown", "Groups Split"):
            check(path)
            z.press_key("2", lambda: z.press(path))
        else:
            press(path)
        if key in ("Groups Split", "Split Hidden"):
            require(z.get_subtool_count() > s["count"], "No new subtools after split")
        if op == "brush":
            require(
                z.get_title("Brush:Item Info").rstrip(".").lower() == key.lower(),
                "Brush did not change",
            )
        if op == "stroke_type":
            require(z.get(path), "Stroke type did not change")
        if key in ("Delete", "MergeDown", "Paste", "Duplicate", "Move Up", "Move Down"):
            expected = {"Delete": -1, "MergeDown": -1, "Paste": 1, "Duplicate": 1}.get(
                key, 0
            )
            require(
                z.get_subtool_count() == s["count"] + expected
                and (expected or s["index"] != z.get_active_subtool_index()),
                "Action did not produce expected change",
            )
    elif op == "switch":
        require(p["path"] in catalog["switches"], "Unknown switch")
        toggle(p["path"], p["enabled"])
    elif op == "slider":
        k = p["path"]
        v = p["value"]
        require(k in catalog["sliders"], "Unknown slider")
        check(k)
        low, high = limits(k)
        require(low <= v <= high, f"Range {low} to {high}")
        z.set(k, v)
        return dict(active=state(), control=inspect(k))
    elif op == "fill":
        require(p["confirm"], "Confirm fill")
        if z.get("Texture:Item Info"):
            press("Texture:Texture Off")
        toggle("Draw:Rgb", True)
        z.set("Draw:Rgb Intensity", p["intensity"])
        z.set_color(*p["rgb"])
        toggle("Tool:Polypaint:Colorize", True)
        press("Color:FillObject")
    elif op == "color":
        z.set_color(*p["rgb"])
    elif op == "transform":
        z.set_transform(*p["values"])
        return dict(active=state(), transform=z.get_transform())
    elif op == "stroke":
        require(p["confirm"] and z.get("Transform:Edit"), "Confirm stroke in Edit mode")
        coords = tuple(v for xy in p["points"] for v in xy)
        width, height = z.get("Document:Width"), z.get("Document:Height")
        require(
            all(0 <= x < width and 0 <= y < height for x, y in p["points"]),
            "Point outside document",
        )
        if p.get("smooth"):
            # The embedded shortcut parser requires a base key with the modifier.
            z.press_key("SHIFT+0", lambda: z.canvas_click(*coords))
        else:
            z.canvas_click(*coords)
    elif op == "blender_source":
        return blender_source(s)
    elif op == "blender_import":
        require(blender_source(s) == p["source_frame"], "Source changed")
        require(p["file"].lower().endswith(".obj"), "Expected OBJ")
        press(ST + "Duplicate")
        uid = z.get_subtool_id()
        require(
            uid != s["id"] and z.get_subtool_count() == s["count"] + 1,
            "Duplicate failed",
        )
        index(s["id"])
        level = "Tool:Geometry:SDiv"
        if z.get_max(level) > z.get(level):
            press("Tool:Geometry:Del Higher")
        if z.get(level) > 1:
            press("Tool:Geometry:Del Lower")
        require(z.get_subtool_id() == uid and z.get_max(level) <= 1, "Check duplicate")
        file_press("Tool:Import", p["file"])
        require(
            z.get_subtool_id() != s["id"]
            and z.get_active_tool_index() == s["tool"]
            and z.get_subtool_count() == s["count"] + 1,
            "Inspect import",
        )
        index(s["id"])
    elif op == "append":
        append(s, p["file"], p["source_index"])
    elif op == "export_one":
        export_one(s, p["file"])
    elif op == "export_texture":
        press(TM + "Clone Txtr")
        file_press("Texture:Export", p["file"], True)
    elif op in ("obj", "ztl", "zpr"):
        file_press(
            {"obj": "Tool:Export", "ztl": "Tool:Save As", "zpr": "File:Save As"}[op],
            p["file"],
            True,
        )
    elif op == "texture_start":
        k = "Texture:" + p["name"]
        if p.get("file"):
            require(not z.exists(k), "Texture name already present")
            file_press("Texture:Import", p["file"])
        require(
            z.exists(k) and z.get_title(k) == p["name"], "Texture missing from palette"
        )
        require(not z.exists("PopUp:Texture Off"), "Close existing texture picker")
        press(TM + "TextureMap")
    elif op == "texture_finish":
        k = "PopUp:" + p["name"]
        require(
            z.exists("PopUp:Texture Off")
            and z.exists(k)
            and z.get_title(k) == p["name"],
            "Texture picker unavailable. Check UI.",
        )
        z.press(k)
        require(z.get_title(TM + "TextureMap") == p["name"], "Check texture assignment")
    elif op == "rename_root":
        require(s["index"] == 0, "Only root can be renamed via set_tool_path")
        z.set_tool_path(s["tool"], p["name"])
        z.update(redraw_ui=True)
        require(name() == p["name"], "Rename failed")
    else:
        raise ValueError("Unknown operation")
    return state()
