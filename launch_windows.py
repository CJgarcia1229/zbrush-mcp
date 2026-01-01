"""Launch one installed ZBrush instance with the local plugin, without global changes."""

import os
import subprocess
import sys
from pathlib import Path

from configure import require_standard_user
from paths import LOCAL


def launch(exe):
    if sys.platform != "win32":
        raise SystemExit("This launcher is for native Windows.")
    require_standard_user()
    app = Path(exe).resolve()
    if not app.is_file() or app.name.lower() != "zbrush.exe":
        raise SystemExit("Supply the path to your installed ZBrush.exe.")
    plugin = LOCAL / "plugin"
    if not (plugin / "bridge.py").is_file():
        raise SystemExit("Run configure.py first.")
    if ";" in str(plugin):
        raise SystemExit("Use an installation path without semicolons.")
    paths = [plugin.as_posix(), os.getenv("ZBRUSH_PLUGIN_PATH", "")]
    env = dict(os.environ, ZBRUSH_PLUGIN_PATH=";".join(filter(None, paths)))
    subprocess.Popen([str(app)], cwd=app.parent, env=env)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python launch_windows.py <path to ZBrush.exe>")
    launch(sys.argv[1])
