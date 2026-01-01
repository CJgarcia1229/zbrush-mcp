"""Run once in Blender. Only accept local mesh jobs for this instance."""

import json
import os
import re
import subprocess
import time
import uuid
from array import array
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent / ".local" / "exchange" / "blender"
INSTANCE = uuid.uuid4().hex
last = 0


def write(name, data):
    tmp = ROOT / uuid.uuid4().hex
    with tmp.open("x") as stream:
        json.dump(data, stream)
    os.replace(tmp, ROOT / name)


def receive(path, key):
    ctx = bpy.context
    if os.environ.pop("ZBMCP_NEW_SCENE", None) == "1":
        ctx.window.scene = bpy.data.scenes.new("ZBrush")
    layer = ctx.view_layer
    old = layer.active_layer_collection
    collection = bpy.data.collections.new("ZBrush " + key[:8])
    ctx.scene.collection.children.link(collection)
    collection["zbrush_link"] = key
    collection["zbrush_session"] = INSTANCE
    try:
        layer.active_layer_collection = layer.layer_collection.children[collection.name]
        bpy.ops.object.select_all(action="DESELECT")
        status = import_mesh(path)
        if "FINISHED" not in status or len(collection.objects) != 1:
            raise ValueError("Import failed")
        collection.objects[0].name = "ZBrush Mesh"
        for child in layer.layer_collection.children:
            if (
                child.collection != collection
                and child.collection.get("zbrush_session") == INSTANCE
            ):
                child.hide_viewport = True
        # Frame only the imported selection. Leave other editors alone.
        for area in ctx.screen.areas if ctx.screen else []:
            if area.type == "VIEW_3D" and not area.spaces.active.local_view:
                region = next(r for r in area.regions if r.type == "WINDOW")
                with ctx.temp_override(area=area, region=region):
                    if bpy.ops.view3d.view_selected.poll():
                        bpy.ops.view3d.view_selected(use_all_regions=False)
                break
        return dict(collection=collection.name)
    except Exception:
        layer.active_layer_collection = old
        if not collection.objects:
            bpy.data.collections.remove(collection)
        raise


def has_ngons(obj, graph):
    faces = obj.evaluated_get(graph).data.polygons
    sizes = array("i", [0]) * len(faces)
    faces.foreach_get("loop_total", sizes)
    return max(sizes, default=0) > 4


def export(path, key, objects=None):
    ctx = bpy.context
    if objects is None:
        matches = [
            c for c in ctx.scene.collection.children if c.get("zbrush_link") == key
        ]
        if len(matches) != 1 or path.exists():
            return dict(error="Missing or ambiguous linked collection or file conflict")
        objects = [
            o for o in matches[0].all_objects if o.type == "MESH" and o.visible_get()
        ]
    if path.exists() or path.is_symlink():
        raise ValueError("Output conflict")
    if not objects:
        return dict(error="No visible meshes to send")
    layer = ctx.view_layer
    selected, active = list(ctx.selected_objects), layer.objects.active
    temporary = []
    try:
        bpy.ops.object.select_all(action="DESELECT")
        graph = ctx.evaluated_depsgraph_get()
        ngons = {obj for obj in objects if has_ngons(obj, graph)}
        targets = set(objects) - ngons
        for obj in ngons:
            copy = obj.copy()
            temporary.append(copy)
            ctx.scene.collection.objects.link(copy)
            copy.modifiers.new("ZBrush n-gons", "TRIANGULATE").min_vertices = 5
            targets.add(copy)
        layer.update()
        for obj in targets:
            obj.select_set(True)
        if set(ctx.selected_objects) != targets:
            return dict(error="Check selection restrictions in Blender")
        status = bpy.ops.wm.obj_export(
            filepath=str(path),
            check_existing=False,
            forward_axis="NEGATIVE_Z",
            up_axis="Y",
            global_scale=1.0,
            export_selected_objects=True,
            apply_modifiers=True,
            export_materials=False,
            export_normals=False,
            export_uv=True,
            export_triangulated_mesh=False,
        )
        if "FINISHED" not in status:
            raise ValueError("Export failed")
        return dict(objects=len(objects), triangulated=bool(ngons))
    finally:
        for obj in temporary:
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.ops.object.select_all(action="DESELECT")
        for obj in selected:
            obj.select_set(True)
        layer.objects.active = active


def exchange():
    global last
    if ROOT.resolve() != ROOT:
        return None
    now = time.time()
    if now - last > 1:
        marker = ROOT / "blender.json"
        if marker.is_file() and not marker.is_symlink():
            peer = json.loads(marker.read_bytes())
            if (
                peer.get("instance") != INSTANCE
                and abs(now - peer.get("time", 0)) < 5
                and last
            ):
                return 0.5
        write("blender.json", dict(instance=INSTANCE, time=now))
        last = now
    req, busy = ROOT / "request.json", ROOT / "busy.json"
    if not req.is_file() or req.is_symlink() or busy.exists():
        return 0.12
    try:
        data = json.loads(req.read_bytes())
    except (OSError, ValueError):
        return 0.12
    if data.get("instance") != INSTANCE:
        return 0.12
    req.rename(busy)
    job = data.get("job")
    try:
        key = data["link"]
        if not all(re.fullmatch("[0-9a-f]{32}", x) for x in (job, key)):
            raise ValueError("Invalid job")
        path = ROOT / (job + ".obj")
        if path.is_symlink() or now > data["until"]:
            raise ValueError("Expired or invalid input")
        if bpy.context.mode != "OBJECT":
            result = dict(error="Switch Blender to Object Mode")
        elif data["op"] == "receive" and job == key:
            result = receive(path, key)
        elif data["op"] == "return":
            result = export(path, key)
        else:
            raise ValueError("Invalid request")
    except Exception:
        result = dict(
            error="Blender transfer failed. Check Object Mode and linked collection."
        )
    write("reply.json", dict(job=job, **result))
    busy.unlink()
    return 0.2


def import_mesh(path):
    return bpy.ops.wm.obj_import(
        filepath=str(path),
        forward_axis="NEGATIVE_Z",
        up_axis="Y",
        global_scale=1.0,
        clamp_size=0.0,
        use_split_objects=False,
        use_split_groups=False,
        validate_meshes=False,
    )


BASE = Path(__file__).resolve().parent
pending = None
message = "Ready"


def status(text):
    global message
    message = text
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def start(action, uid=None):
    global pending
    ctx = bpy.context
    if pending or ctx.mode != "OBJECT":
        raise ValueError("Busy or outside Object Mode")
    job = uuid.uuid4().hex
    obj = ctx.active_object
    settings = {}
    matrix = None
    if action in ("send", "remesh"):
        if action == "remesh":
            if not obj or obj.type != "MESH" or not obj.select_get():
                raise ValueError("Select an active mesh")
            matrix = obj.matrix_world.copy()
            matrix.inverted()
            settings = {k: getattr(ctx.scene, "zb_" + k) for k in PROPS}
            objects = [obj]
        else:
            objects = [
                o for o in ctx.selected_objects if o.type == "MESH" and o.visible_get()
            ]
        result = export(ROOT / (job + ".obj"), None, objects)
        if "error" in result:
            raise ValueError(result["error"])
    exe = BASE / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.is_file():
        raise ValueError("Install the bridge virtual environment")
    process = subprocess.Popen(
        [
            str(exe),
            str(BASE / "button_worker.py"),
            job,
            json.dumps([action, INSTANCE, uid, settings]),
        ],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    pending = (process, job, action, ctx.scene, obj, matrix, time.monotonic())
    status("ZRemeshing…" if action == "remesh" else "Transferring…")


def finish():
    global pending
    process, job, action, scene, obj, matrix, t0 = pending
    if process.poll() is None:
        return
    pending = None
    report = ROOT / (job + ".json")
    if process.returncode or not report.is_file():
        raise ValueError("Bridge worker failed")
    result = json.loads(report.read_bytes())
    report.unlink()
    if "error" in result:
        raise ValueError(result["error"])
    if action == "remesh":
        ctx = bpy.context
        if (
            ctx.scene != scene
            or ctx.mode != "OBJECT"
            or ctx.active_object != obj
            or obj.matrix_world != matrix
            or not obj.visible_get()
        ):
            raise ValueError("Selection changed. Result saved in exchange.")
        path = ROOT / (job + "_quad.obj")
        if path.is_symlink():
            raise ValueError("Invalid result")
        bpy.ops.object.select_all(action="DESELECT")
        if "FINISHED" not in import_mesh(path) or len(ctx.selected_objects) != 1:
            raise ValueError("Import failed")
        new = ctx.selected_objects[0]
        if new == obj or new.type != "MESH" or not new.data.polygons:
            raise ValueError("Empty result")
        new.name = obj.name + " ZRemesh"
        ctx.view_layer.update()
        new.data.transform(matrix.inverted() @ new.matrix_world)
        new.matrix_world = matrix
        for col in obj.users_collection:
            if new.name not in col.objects:
                col.objects.link(new)
        for col in list(new.users_collection):
            if col not in obj.users_collection:
                col.objects.unlink(new)
        obj.hide_set(True)
        ctx.view_layer.objects.active = new
        new.select_set(True)
        path.unlink()
    if action in ("send", "remesh"):
        (ROOT / (job + ".obj")).unlink(missing_ok=True)
    status(f"{result['message']} · {time.monotonic() - t0:.1f}s")


def service():
    if pending:
        finish()
    button = ROOT / "button.json"
    if button.is_file() and not button.is_symlink():
        data = json.loads(button.read_bytes())
        if data["instance"] == INSTANCE:
            button.unlink()
            if time.time() < data["until"] and data["action"] in (
                "receive",
                "return",
                "send",
            ):
                start(data["action"], data["uid"])


class ZB_OT_exchange(bpy.types.Operator):
    bl_idname = "zbrush.exchange"
    bl_label = "ZBrush Link"
    action: bpy.props.EnumProperty(
        items=[(x, x, "") for x in ("send", "receive", "return", "remesh")]
    )

    def execute(self, context):
        try:
            start(self.action)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


PROPS = dict(
    target=bpy.props.FloatProperty(
        name="Target (thousands)", default=5, min=0.1, max=100, precision=1
    ),
    adaptive=bpy.props.IntProperty(name="Adaptive Size", default=50, min=0, max=100),
    adapt=bpy.props.BoolProperty(name="Adapt", default=True),
    edges=bpy.props.BoolProperty(name="Detect Edges"),
    border=bpy.props.BoolProperty(name="Freeze Border"),
)


class ZB_PT_link(bpy.types.Panel):
    bl_label = "ZBrush Link"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "ZBrush"

    def draw(self, context):
        layout = self.layout
        import textwrap

        for line in textwrap.wrap(message, max(20, int(context.region.width / 8))):
            layout.label(text=line)
        col = layout.column()
        col.enabled = not pending and context.mode == "OBJECT"
        col.operator(
            "zbrush.exchange", text="Get from ZBrush", icon="IMPORT"
        ).action = "receive"
        col.operator(
            "zbrush.exchange", text="Send Selected to ZBrush", icon="EXPORT"
        ).action = "send"
        col.operator(
            "zbrush.exchange", text="Return Linked Collection", icon="FILE_REFRESH"
        ).action = "return"
        box = col.box()
        box.label(text="ZRemesher · Active Mesh")
        for key in PROPS:
            box.prop(context.scene, "zb_" + key)
        box.operator(
            "zbrush.exchange", text="ZRemesh", icon="MOD_REMESH"
        ).action = "remesh"
        if context.mode != "OBJECT":
            layout.label(text="Switch to Object Mode")


def tick():
    try:
        service()
        return exchange()
    except Exception as exc:
        status(str(exc) or "Transfer failed")
        return 0.25


def uninstall():
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    if getattr(bpy, "_zb_uninstall", None) is uninstall:
        del bpy._zb_uninstall
    for cls in (ZB_PT_link, ZB_OT_exchange):
        bpy.utils.unregister_class(cls)
    for key in PROPS:
        delattr(bpy.types.Scene, "zb_" + key)


if ROOT.resolve() != ROOT:
    raise ValueError("Invalid exchange directory")
ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
previous = getattr(bpy, "_zb_uninstall", None)
if previous:
    previous()
for key, prop in PROPS.items():
    setattr(bpy.types.Scene, "zb_" + key, prop)
for cls in (ZB_OT_exchange, ZB_PT_link):
    bpy.utils.register_class(cls)
bpy._zb_uninstall = uninstall
bpy.app.timers.register(tick, persistent=True)
