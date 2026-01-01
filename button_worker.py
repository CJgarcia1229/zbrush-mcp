"""Short-lived local client. Never wait for ZBrush inside a Blender timer."""

import json
import re
import sys
from blender_link import (
    ROOT,
    connected,
    geometry,
    send_to_blender,
    pull_from_blender,
    path_for,
    transaction,
    write,
)
from client import call


def perform(job, action, instance, uid, settings):
    if instance != connected():
        raise ValueError("Another Blender instance is connected")
    if action in ("receive", "return"):
        uid = uid or call("scene")["id"]
        if action == "receive":
            send_to_blender(uid)
            return "Received from ZBrush"
        result = pull_from_blender(uid, True)
        return f"Returned {result['faces']:,} faces"
    if action not in ("remesh", "send"):
        raise ValueError("Unknown operation")
    path, file = path_for(str(ROOT / (job + ".obj")), [".obj"])
    geometry(path)
    with transaction() as send:
        s = send("scene")
        if uid and uid != s["id"]:
            raise ValueError("Selection changed")
        uid = s["id"]
        if action == "send":
            frame = send("blender_source", expected_id=uid)
            send(
                "blender_import",
                expected_id=uid,
                file=file,
                source_frame=frame,
                timeout=180,
            )
            return "Added a new ZBrush subtool"
        dst = ROOT / (job + "_quad.obj")
        path_for(str(dst), [".obj"], True)
        faces = send(
            "remesh", expected_id=uid, file=file, settings=settings, timeout=600
        )
    path_for(str(dst), [".obj"])
    clean = dst.with_suffix(".tmp")
    with dst.open("rb") as src, clean.open("xb") as out:
        for line in src:
            if line.startswith((b"v ", b"f ", b"vt ", b"vn ")):
                out.write(line)
    clean.replace(dst)
    count = geometry(dst)[1]
    if count != faces[0]:
        raise RuntimeError("Face count mismatch")
    return f"ZRemeshed to {count:,} faces"


if __name__ == "__main__":
    job = sys.argv[1]
    if not re.fullmatch("[a-f0-9]{32}", job):
        raise ValueError("Invalid job")
    try:
        result = dict(message=perform(job, *json.loads(sys.argv[2])))
    except (OSError, KeyError, ValueError, RuntimeError, TimeoutError) as e:
        result = dict(
            error=str(e)
            if isinstance(e, (RuntimeError, ValueError, TimeoutError))
            else "Check the ZBrush connection and send again"
        )
    write(ROOT / (job + ".json"), result)
