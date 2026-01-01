"""Run once in Blender. Only accept local mesh jobs for this instance."""

import json
import os
import re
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
        status = bpy.ops.wm.obj_import(
            filepath=str(path),
            forward_axis="NEGATIVE_Z",
            up_axis="Y",
            global_scale=1.0,
            clamp_size=0.0,
            use_split_objects=False,
            use_split_groups=False,
            validate_meshes=False,
        )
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


def export(path, key):
    ctx = bpy.context
    matches = [c for c in ctx.scene.collection.children if c.get("zbrush_link") == key]
    if len(matches) != 1 or path.exists():
        return dict(error="Missing or ambiguous linked collection or file conflict")
    objects = [
        o for o in matches[0].all_objects if o.type == "MESH" and o.visible_get()
    ]
    if not objects:
        return dict(error="No visible meshes in linked collection")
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
            matches[0].objects.link(copy)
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


def tick():
    global last
    if ROOT.resolve() != ROOT:
        return None
    now = time.time()
    if now - last > 1:
        write("blender.json", dict(instance=INSTANCE, time=now))
        last = now
    req, busy = ROOT / "request.json", ROOT / "busy.json"
    if not req.is_file() or req.is_symlink() or busy.exists():
        return 0.25
    try:
        data = json.loads(req.read_bytes())
    except (OSError, ValueError):
        return 0.25
    if data.get("instance") != INSTANCE:
        return 0.25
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


if ROOT.resolve() != ROOT:
    raise ValueError("Invalid exchange directory")
ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
previous = bpy.app.driver_namespace.get("_zbrush_tick")
if previous and bpy.app.timers.is_registered(previous):
    bpy.app.timers.unregister(previous)
bpy.app.driver_namespace["_zbrush_tick"] = tick
bpy.app.timers.register(tick)
