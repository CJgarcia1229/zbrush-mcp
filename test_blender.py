"""Exercise link guards without a running application."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import blender_link as link


class BlenderLinkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(patch.object(link, "ROOT", self.root))
        self.enterContext(patch("paths.EXCHANGE", self.root))
        self.enterContext(patch.object(link, "session", return_value="session"))
        self.sender = self.enterContext(
            patch.object(link, "transaction")
        ).return_value.__enter__.return_value
        self.state = dict(tool=1, id=5, sdiv=2)
        self.frame = dict(export=[2, 1, 0, 0])
        self.sender.side_effect = lambda op, **kw: (
            self.frame if op == "blender_source" else self.state
        )
        link.write(self.root / "blender.json", dict(instance="one", time=time.time()))
        link.write(
            self.root / "link.json",
            dict(
                source=5,
                tool=1,
                sdiv=2,
                instance="one",
                session="session",
                key="a" * 32,
                source_frame=self.frame,
            ),
        )

    def test_stale(self):
        self.assertTrue(link.blender_status()["linked"])
        for field in ("tool", "id", "sdiv"):
            with patch.dict(self.state, {field: 9}), self.assertRaises(RuntimeError):
                link.pull_from_blender(5, True)
        with (
            patch.dict(self.frame, export=[5, 1, 0, 0]),
            self.assertRaises(RuntimeError),
        ):
            link.pull_from_blender(5, True)
        link.write(self.root / "blender.json", dict(instance="two", time=time.time()))
        self.assertFalse(link.blender_status()["linked"])
        with self.assertRaises(RuntimeError):
            link.pull_from_blender(5, True)
        self.assertFalse((self.root / "request.json").exists())

    def test_confirm_and_busy(self):
        with self.assertRaises(ValueError):
            link.pull_from_blender(5, False)
        (self.root / "busy.json").touch()
        with self.assertRaises(RuntimeError):
            link.pull_from_blender(5, True)

    def test_geometry(self):
        path = self.root / "mesh.obj"
        path.write_text("v -1 0 0\nv 2 0 1\nv 0 6 0\nf 1 2 3\n")
        self.assertEqual(link.geometry(path), (3, 1, [-1, 0, 0, 2, 6, 1]))
        for line in ("v nan 0 2", "v 1 2", "v 1 2 3"):
            path.write_text(line)
            with self.assertRaises(ValueError):
                link.geometry(path)

    def test_selection_changes_during_export(self):
        def change(instance, op, key, job):
            (self.root / (job + ".obj")).write_text(
                "v 0 0 1\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
            )
            self.state["id"] = 7

        with patch.object(link, "request", change), self.assertRaises(RuntimeError):
            link.pull_from_blender(5, True)
        self.assertNotIn(
            "blender_import", [c.args[0] for c in self.sender.call_args_list]
        )


class DiscoveryTests(unittest.TestCase):
    def test_override_wins(self):
        with patch.dict(os.environ, {"ZBMCP_BLENDER": "chosen-blender"}):
            self.assertEqual(link.find_blender(), "chosen-blender")

    def test_versioned_installations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(link.windows_blender(root))
            for version in ("4.9", "4.10", "5.0 alpha", "6.0"):
                folder = root / "Blender Foundation" / ("Blender " + version)
                folder.mkdir(parents=True)
                if version != "6.0":
                    (folder / "blender.exe").touch()
            expected = root / "Blender Foundation" / "Blender 4.10" / "blender.exe"
            self.assertEqual(link.windows_blender(root), str(expected))

    @unittest.skipUnless(os.name == "nt", "Windows path lookup")
    def test_windows_path_precedes_program_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "blender.exe"
            exe.touch()
            with patch.dict(os.environ, {"ZBMCP_BLENDER": "", "PATH": tmp}):
                self.assertEqual(link.find_blender(), str(exe))

    @unittest.skipIf(os.name == "nt", "Linux path lookup")
    def test_linux_fallback(self):
        with (
            patch.dict(os.environ, {"ZBMCP_BLENDER": ""}),
            patch.object(
                link.shutil, "which", side_effect=[None, "/usr/bin/blender"]
            ) as which,
        ):
            self.assertEqual(link.find_blender(), "/usr/bin/blender")
            self.assertIn("/usr/bin", which.call_args.kwargs["path"].split(":"))
