"""Portable tests. All queue activity is confined to a temporary directory."""

import asyncio
import json
import os
import runpy
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import client
from paths import BASE, path_for


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path.home(), prefix="bridge test ")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        exchange = patch("paths.EXCHANGE", self.folder)
        exchange.start()
        self.addCleanup(exchange.stop)
        root = patch.object(client, "ROOT", self.folder)
        root.start()
        self.addCleanup(root.stop)

    def test_paths(self):
        f = self.folder / "a b.obj"
        _, mapped = path_for(str(f), [".obj"], True)
        self.assertEqual(
            mapped, str(f) if os.name == "nt" else "Z:" + str(f).replace("/", "\\")
        )
        f.with_suffix(".mtl").touch()
        with self.assertRaises(ValueError):
            path_for(str(f), [".obj"], True)
        f.touch()
        self.assertEqual(path_for(str(f), [".obj"])[1], mapped)
        for bad in [
            str(f),
            "relative.obj",
            str(Path.home() / "outside.obj"),
            str(self.folder / "a.exe"),
            str(self.folder / "CON.obj"),
            str(Path.home().parent / "outside.obj"),
        ]:
            with self.assertRaises(ValueError):
                path_for(bad, [".obj"], True)

    def test_busy_and_stale(self):
        with client.transaction():
            with self.assertRaises(RuntimeError):
                with client.transaction():
                    pass
        with self.assertRaises(RuntimeError):
            client.call("scene")
        (self.folder / "alive.json").write_text(json.dumps({"time": 0}))
        with self.assertRaises(RuntimeError):
            client.call("scene")
        (self.folder / "alive.json").write_text(
            json.dumps({"time": time.time(), "token": "test"})
        )
        (self.folder / "running.json").touch()
        with self.assertRaises(RuntimeError):
            client.call("scene")
        self.assertFalse((self.folder / "request.json").exists())

    def test_transport(self):
        (self.folder / "alive.json").write_text(
            json.dumps({"time": time.time(), "token": "test"})
        )

        def respond():
            end = time.monotonic() + 3
            while time.monotonic() < end:
                if (self.folder / "request.json").exists():
                    req = client.read("request.json")
                    (self.folder / "request.json").unlink()
                    temp = self.folder / "reply.tmp"
                    temp.write_text(
                        json.dumps(
                            {"id": req["id"], "result": [req["token"], req["op"]]}
                        )
                    )
                    temp.replace(self.folder / "reply.json")
                    return
                time.sleep(0.02)

        thread = threading.Thread(target=respond)
        thread.start()
        self.assertEqual(client.call("scene", timeout=4), ["test", "scene"])
        thread.join()

    def test_capture_requires_opt_in(self):
        import window

        with patch.dict(os.environ, {"ZBMCP_ALLOW_VIEWPORT": "0"}):
            with self.assertRaisesRegex(RuntimeError, "disabled"):
                window.capture(480)

    def test_canvas_refresh_and_cleanup(self):
        from io import BytesIO
        from PIL import Image
        import window

        colors = iter(["red", "blue"])
        targets = []

        def export(op, file):
            self.assertEqual(op, "canvas")
            target = next(self.folder.iterdir()) / "canvas.psd"
            self.assertEqual(file, path_for(target, {".psd"}, True)[1])
            targets.append(file)
            target.touch()
            return True

        decode = Image.open
        with (
            patch.dict(os.environ, {"ZBMCP_ALLOW_VIEWPORT": "1"}),
            patch.object(window, "EXCHANGE", self.folder),
            patch.object(window, "call", side_effect=export),
            patch.object(Image, "open", side_effect=lambda *a, **k: Image.new(
                "RGB", (960, 540), next(colors)
            )),
        ):
            first = window.capture(480)
            second = window.capture(480)
            self.assertNotEqual(first, second)
            self.assertNotEqual(*targets)
            with decode(BytesIO(second)) as image:
                self.assertEqual(image.size, (480, 270))
            self.assertFalse(list(self.folder.iterdir()))

    def test_canvas_failure_never_falls_back_to_window(self):
        import window

        with (
            patch.dict(os.environ, {"ZBMCP_ALLOW_VIEWPORT": "1"}),
            patch.object(window, "EXCHANGE", self.folder),
            patch.object(window, "call", side_effect=RuntimeError("export failed")),
            patch.object(window, "health") as health,
        ):
            with self.assertRaisesRegex(RuntimeError, "export failed"):
                window.capture(480)
            health.assert_not_called()
            self.assertFalse(list(self.folder.iterdir()))

    def test_control_allowlist(self):
        import types
        fake = types.ModuleType("zbrush")
        fake.commands = types.SimpleNamespace(exists=lambda key: self.fail(key))
        with patch.dict(sys.modules, {"zbrush": fake}):
            dispatch = runpy.run_path(str(BASE / "actions.py"))["dispatch"]
            self.assertEqual(dispatch("inspect", {"paths": ["Other:Private"]}),
                             {"Other:Private": None})

    def test_stdio(self):
        for path in BASE.glob("*.py"):
            shutil.copy(path, self.folder)

        async def run():
            params = StdioServerParameters(
                command=sys.executable, args=[str(self.folder / "server.py")]
            )
            async with stdio_client(params) as pipes, ClientSession(*pipes) as session:
                await session.initialize()
                tools = await session.list_tools()
                self.assertEqual(len(tools.tools), 39)
                result = await session.call_tool("status", {})
                self.assertFalse(json.loads(result.content[0].text)["connected"])
                bad = await session.call_tool(
                    "subtool_action", {"expected_id": 1, "action": "arbitrary"}
                )
                self.assertTrue(bad.isError)

        asyncio.run(run())

    @unittest.skipUnless(os.name == "nt", "Windows message loop")
    def test_native_timer(self):
        import ctypes as ct
        import types
        from ctypes import wintypes

        import configure
        import window

        base = self.folder
        local = base / ".local"
        queue = local / "queue"
        for name in ["runtime.py", "actions.py", "catalog.py"]:
            shutil.copy(BASE / name, base)
        with patch.multiple(configure, BASE=base, LOCAL=local, ROOT=queue):
            configure.configure()
        fake = types.ModuleType("zbrush")
        fake.commands = types.SimpleNamespace(exists=lambda path: False)
        with (
            patch.dict(sys.modules, {"zbrush": fake}),
            patch.object(client, "ROOT", queue),
        ):
            runpy.run_path(str(local / "plugin" / "bridge.py"))
            state = sys._zb_mcp
            self.addCleanup(state.stop)
            result = []

            def request():
                result.append(client.call("inspect", paths=["Unknown"], timeout=5))

            msg = wintypes.MSG()
            user = ct.windll.user32
            end = time.monotonic() + 7
            worker = None
            while not result and time.monotonic() < end:
                if user.PeekMessageW(ct.byref(msg), None, 0, 0, 1):
                    user.DispatchMessageW(ct.byref(msg))
                if worker is None and (queue / "alive.json").exists():
                    worker = threading.Thread(target=request)
                    worker.start()
                time.sleep(0.005)
            self.assertEqual(result, [{"Unknown": None}])
            worker.join()
            self.assertEqual(client.health()["pid"], os.getpid())
            with self.assertRaisesRegex(RuntimeError, "not ZBrush"):
                window.windows_image(os.getpid())


if __name__ == "__main__":
    unittest.main()
