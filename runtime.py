"""ZBrush UI-thread dispatcher. Load once via ZScript > Python Scripting > Load."""

import atexit
import ctypes as ct
import json
import os
import sys
import time
import traceback
import types
from pathlib import Path

base = Path(__file__).resolve().parent
root = base / ".local" / "queue"
root.mkdir(exist_ok=True, parents=True)


def log(msg):
    with (root / "bridge.log").open("a", encoding="utf8") as f:
        print(time.time(), msg, file=f)


log("initializing")


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf8")
    # A reader on Windows may briefly prevent replacement.
    for attempt in range(6):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.005)


u = ct.windll.user32
u.SetTimer.restype = ct.c_size_t
u.KillTimer.argtypes = [ct.c_void_p, ct.c_size_t]
state = types.SimpleNamespace(timer=0, busy=False, last=0, token=os.urandom(12).hex())


def stop():
    if state.timer:
        u.KillTimer(None, state.timer)
        state.timer = 0


def tick(*args):
    if state.busy or not state.timer:
        return
    state.busy = True
    try:
        now = time.time()
        if now - state.last > 2:
            state.last = now
            write(
                root / "alive.json", dict(token=state.token, time=now, pid=os.getpid())
            )
        request = root / "request.json"
        if not request.exists():
            return
        job = root / "running.json"
        if job.exists():
            return
        request.rename(job)
        req = {}
        try:
            req = json.loads(job.read_text(encoding="utf8"))
            if req["token"] != state.token or time.time() > req["deadline"]:
                raise ValueError("Expired request or another session")
            result = {"result": dispatch(req["op"], req["params"])}
        except BaseException:
            result = {"error": "ZBrush operation failed"}
        write(root / "reply.json", dict(result, id=req.get("id")))
        job.unlink()
    except BaseException:
        log(traceback.format_exc())
    finally:
        state.busy = False


def dispatch(op, p):
    import runpy

    return runpy.run_path(str(base / "actions.py"))["dispatch"](op, p)


def start():
    previous = getattr(sys, "_zb_mcp", None)
    if previous:
        previous.stop()
        atexit.unregister(previous.stop)
    state.stop = stop
    state.callback = ct.WINFUNCTYPE(
        None, ct.c_void_p, ct.c_uint, ct.c_size_t, ct.c_ulong
    )(tick)
    state.timer = u.SetTimer(None, 0, 250, state.callback)
    if not state.timer:
        raise ct.WinError()
    sys._zb_mcp = state
    atexit.register(stop)
    log("timer " + str(state.timer))


try:
    start()
    dispatch("install_buttons", {})
except BaseException:
    log(traceback.format_exc())
