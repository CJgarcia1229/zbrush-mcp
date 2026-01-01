"""Local, single-session Blender mesh exchange. No sockets or executable requests."""

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from client import health, transaction
from paths import BASE, EXCHANGE, path_for

ROOT = EXCHANGE / "blender"


def prepare():
    if ROOT.resolve() != ROOT:
        raise ValueError("Invalid exchange directory")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)


def write(path, data):
    tmp = ROOT / uuid.uuid4().hex
    with tmp.open("x") as stream:
        json.dump(data, stream)
    tmp.replace(path)


def read(path):
    if path.is_symlink():
        raise ValueError("Unexpected link")
    return json.loads(path.read_bytes())


def session():
    return hashlib.sha256(health()["token"].encode()).hexdigest()


def connected():
    try:
        a = read(ROOT / "blender.json")
        if abs(time.time() - a["time"]) < 6:
            return a["instance"]
    except (OSError, ValueError, KeyError):
        pass
    return None


def blender_status() -> dict:
    """Check the local Blender listener and the last successful send."""
    prepare()
    instance = connected()
    link = read(ROOT / "link.json") if (ROOT / "link.json").exists() else {}
    try:
        current = session() if instance and link else None
    except (RuntimeError, OSError):
        current = None
    return dict(
        connected=bool(instance),
        source_id=link.get("source"),
        linked=bool(
            instance and instance == link.get("instance") and current == link["session"]
        ),
    )


def request(instance, op, link, job):
    pending = ROOT / "request.json"
    if pending.exists() or (ROOT / "busy.json").exists():
        raise RuntimeError("Previous Blender request pending. Inspect Blender first.")
    write(
        pending,
        dict(instance=instance, op=op, link=link, job=job, until=time.time() + 10),
    )
    reply = ROOT / "reply.json"
    end = time.monotonic() + 180
    while time.monotonic() < end:
        if reply.exists():
            result = read(reply)
            if result["job"] == job:
                if "error" in result:
                    raise RuntimeError(result["error"])
                return result
        time.sleep(0.08)
    raise TimeoutError("Blender outcome unknown. Inspect before retrying.")


def windows_blender(program_files):
    """Prefer the highest numbered stable Blender Foundation installation."""
    root = program_files / "Blender Foundation"
    versions = []
    for exe in root.glob("Blender */blender.exe"):
        match = re.fullmatch(r"Blender (\d+(?:\.\d+)+)", exe.parent.name, re.I)
        if match and exe.is_file():
            versions.append((tuple(map(int, match[1].split("."))), exe))
    return str(max(versions)[1]) if versions else None


def find_blender():
    override = os.getenv("ZBMCP_BLENDER")
    if override:
        return override
    # Never implicitly search the working directory for a Windows executable.
    if os.name == "nt":
        for folder in os.get_exec_path():
            exe = Path(folder) / "blender.exe"
            if exe.is_absolute() and exe.is_file():
                return str(exe)
        root = (
            os.getenv("ProgramW6432")
            or os.getenv("ProgramFiles")
            or r"C:\Program Files"
        )
        return windows_blender(Path(root))
    return shutil.which("blender") or shutil.which(
        "blender", path="/usr/local/bin:/usr/bin:/snap/bin"
    )


def send_to_blender(expected_id: int, launch: bool = False) -> dict:
    """Send active subdivision to a fresh Blender collection. Optionally open Blender if offline. Replaces the active link only."""
    prepare()
    with transaction() as send:
        instance = connected()
        if not instance and launch:
            exe = find_blender()
            if not exe:
                raise RuntimeError("Set ZBMCP_BLENDER to the Blender executable")
            subprocess.Popen(
                [exe, "--python", str(BASE / "blender_listener.py")],
                env={**os.environ, "ZBMCP_NEW_SCENE": "1"},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for _ in range(300):
                time.sleep(0.1)
                instance = connected()
                if instance:
                    break
        if not instance:
            raise RuntimeError("Run blender_listener.py in Blender or set launch=True")
        key = uuid.uuid4().hex
        path, file = path_for(str(ROOT / (key + ".obj")), [".obj"], True)
        token = session()
        source = send("blender_source", expected_id=expected_id)
        state = send("obj", expected_id=expected_id, file=file, timeout=180)
        if state["id"] != expected_id or session() != token:
            raise RuntimeError("Selection or session changed")
        # Do not let an OBJ trigger Blender material or external texture reads.
        clean = ROOT / (key + ".tmp")
        with path.open("rb") as src, clean.open("xb") as dst:
            for line in src:
                if line.startswith((b"v ", b"vt ", b"vn ", b"f ")):
                    dst.write(line)
        clean.replace(path)
        result = request(instance, "receive", key, key)
        write(
            ROOT / "link.json",
            dict(
                source=expected_id,
                tool=state["tool"],
                sdiv=state["sdiv"],
                source_frame=source,
                session=token,
                instance=instance,
                key=key,
            ),
        )
        return dict(source_id=expected_id, collection=result["collection"])


def geometry(path):
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    vertices = faces = 0
    with path.open("rb") as stream:
        for line in stream:
            if line.startswith(b"v "):
                xyz = list(map(float, line.split()[1:4]))
                if len(xyz) != 3 or not all(map(math.isfinite, xyz)):
                    raise ValueError("Invalid vertex")
                for i, v in enumerate(xyz):
                    lo[i], hi[i] = min(lo[i], v), max(hi[i], v)
                vertices += 1
            elif line.startswith(b"f "):
                faces += 1
    if not vertices or not faces:
        raise ValueError("No mesh faces")
    return vertices, faces, lo + hi


def pull_from_blender(expected_id: int, confirm: bool) -> dict:
    """Import visible meshes in the linked collection as one new subtool. Hide original only after checking counts and bounds. Keep the original for sculpt layers and paint."""
    if not confirm:
        raise ValueError("Confirm creation of a new mesh subtool")
    prepare()
    with transaction() as send:
        link = read(ROOT / "link.json")

        def check():
            s = send("scene")
            if (
                session() != link["session"]
                or connected() != link["instance"]
                or expected_id != link["source"]
                or s["id"] != expected_id
                or s["tool"] != link["tool"]
                or s["sdiv"] != link["sdiv"]
                or send("blender_source", expected_id=expected_id)
                != link["source_frame"]
            ):
                raise RuntimeError(
                    "Source selection, subdivision or session changed. Send again."
                )

        check()
        job = uuid.uuid4().hex
        path, file = path_for(str(ROOT / (job + ".obj")), [".obj"], True)
        result = request(link["instance"], "return", link["key"], job)
        path_for(str(path), [".obj"])
        vertices, faces, bounds = geometry(path)
        verify, output = path_for(
            str(ROOT / (uuid.uuid4().hex + ".obj")), [".obj"], True
        )
        check()
        s = send(
            "blender_import",
            expected_id=expected_id,
            file=file,
            source_frame=link["source_frame"],
            timeout=180,
        )
        uid = s["id"]
        send("obj", expected_id=uid, file=output, timeout=180)
        v, f, actual = geometry(verify)
        delta = max(abs(a - b) for a, b in zip(bounds, actual))
        span = max(bounds[i + 3] - bounds[i] for i in range(3))
        if (v, f) != (vertices, faces) or delta > max(1e-6, span * 1e-5):
            raise RuntimeError(
                "New subtool failed geometry check. Original kept visible. Inspect both."
            )
        if (
            session() != link["session"]
            or send("blender_source", expected_id=uid)["export"]
            != link["source_frame"]["export"]
        ):
            raise RuntimeError(
                "Export scale or session changed. Inspect both subtools."
            )
        inventory = send("eyes", expected_id=uid, targets=[expected_id], visible=False)
        if any(row["eye"] for row in inventory["subtools"] if row["id"] == expected_id):
            raise RuntimeError("Import verified. Check original visibility.")
        (ROOT / "link.json").unlink()
        return dict(
            original_id=expected_id,
            active_id=uid,
            objects=result["objects"],
            triangulated=result["triangulated"],
            vertices=v,
            faces=f,
            max_bounds_error=delta,
        )
