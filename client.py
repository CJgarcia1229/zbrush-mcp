import json
import os
import time
import uuid
from contextlib import contextmanager

from paths import ROOT


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf8"))


def health():
    if not (ROOT / "alive.json").exists():
        raise RuntimeError(
            "Run configure.py and load .local/plugin/bridge.py in ZBrush"
        )
    a = read("alive.json")
    if abs(time.time() - a["time"]) > 10:
        raise RuntimeError(
            "Bridge not responding. Check ZBrush for a dialog or load .local/plugin/bridge.py."
        )
    return a


@contextmanager
def transaction():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / "lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Another ZBrush request is in progress.") from exc
        yield send


def call(op, **params):
    with transaction() as request:
        return request(op, **params)


def send(op, timeout=90, **params):
    a = health()
    if any((ROOT / n).exists() for n in ("running.json", "request.json")):
        raise RuntimeError(
            "Previous operation pending. Inspect the session before retrying."
        )
    uid = uuid.uuid4().hex
    temp = ROOT / "new.tmp"
    temp.write_text(
        json.dumps(
            dict(
                id=uid,
                token=a["token"],
                deadline=time.time() + 10,
                op=op,
                params=params,
            )
        )
    )
    temp.replace(ROOT / "request.json")
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if (ROOT / "reply.json").exists() and not (ROOT / "running.json").exists():
            reply = read("reply.json")
            if reply["id"] == uid:
                if "error" in reply:
                    raise RuntimeError("ZBrush rejected the operation. Check the sculpt and active selection.")
                return reply["result"]
        time.sleep(0.06)
    raise TimeoutError(
        "Outcome unknown. Check status and modal dialogs. Do not retry automatically."
    )
