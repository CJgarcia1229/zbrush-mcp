"""Generate machine-specific files locally. Never commit the generated directory."""

import json
import sys

from paths import BASE, LOCAL, ROOT, windows_path


def require_standard_user():
    if sys.platform == "win32":
        import ctypes

        if ctypes.windll.shell32.IsUserAnAdmin():
            raise SystemExit("Use a normal PowerShell window as the ZBrush user.")


def configure():
    plugin = LOCAL / "plugin"
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    ROOT.mkdir(mode=0o700, exist_ok=True)
    (LOCAL / "exchange").mkdir(mode=0o700, exist_ok=True)
    plugin.mkdir(mode=0o700, exist_ok=True)
    bridge = plugin / "bridge.py"
    runtime = windows_path(BASE / "runtime.py")
    bridge.write_text(
        "import runpy as _zbmcp_runpy\n_zbmcp_runpy.run_path(" + ascii(runtime) + ")\n",
        encoding="ascii",
    )
    config = {
        "mcpServers": {
            "zbrush": {"command": sys.executable, "args": [str(BASE / "server.py")]}
        }
    }
    target = LOCAL / "mcp.json"
    target.write_text(json.dumps(config, indent=2) + "\n", encoding="utf8")
    print("Load in ZBrush:", windows_path(bridge))
    print("Optional ZBRUSH_PLUGIN_PATH:", windows_path(plugin))
    print("MCP client configuration:", target)


if __name__ == "__main__":
    require_standard_user()
    configure()
