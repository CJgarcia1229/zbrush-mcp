"""Portable checks for the manual bridge. Never contact a running app."""

import os
import runpy
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import button_worker
import install_panel


class ButtonTests(unittest.TestCase):
    def test_startup_hook_is_scoped(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"APPDATA": folder, "XDG_CONFIG_HOME": folder}),
        ):
            with self.assertRaises(ValueError):
                install_panel.install("../other")
            path = install_panel.install("5.3")
            self.assertEqual(path, install_panel.install("5.3"))
            compile(path.read_text(), str(path), "exec")
            path.write_text("existing")
            with self.assertRaises(ValueError):
                install_panel.install("5.3")
            self.assertEqual(path.read_text(), "existing")

    def test_offline_or_foreign_instance(self):
        with (
            patch.object(button_worker, "connected", return_value="other"),
            patch.object(button_worker, "call") as call,
        ):
            with self.assertRaises(ValueError):
                button_worker.perform("a" * 32, "receive", "first", None, {})
            call.assert_not_called()

    def test_remesh_failure_restores_tool_and_settings(self):
        base = Path(__file__).resolve().parent
        z = Mock()
        with patch.dict(sys.modules, {"zbrush": types.SimpleNamespace(commands=z)}):
            remesh = runpy.run_path(str(base / "actions.py"))["remesh"]
        source = {"tool": 3, "id": 42}
        z.get_active_tool_index.return_value = 4
        z.get_subtool_count.return_value = 1
        values = {
            "Tool:Geometry:Target Polygons Count": 5,
            "Tool:Geometry:AdaptiveSize": 50,
        }
        original = values.copy()
        z.get.side_effect = lambda k: values.get(k, 0)
        z.set.side_effect = values.__setitem__
        restore = Mock()
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(
                remesh.__globals__,
                {
                    "__file__": str(Path(folder) / "actions.py"),
                    "blank": Mock(),
                    "file_press": Mock(),
                    "restore": restore,
                    "press": Mock(side_effect=ValueError("cancelled")),
                },
            ),
        ):
            path = (
                Path(folder).resolve()
                / ".local"
                / "exchange"
                / "blender"
                / ("a" * 32 + ".obj")
            )
            opts = dict(target=2, adaptive=20, edges=False, adapt=False, border=False)
            with self.assertRaisesRegex(ValueError, "cancelled"):
                remesh(source, dict(file=str(path), settings=opts))
            self.assertEqual(values, original)
            restore.assert_called_once_with(source)
