"""Host paths and their representations in ZBrush's Windows interpreter."""

import os
import re
import sys
from pathlib import Path

RESERVED = re.compile(
    r"^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]) *($|\.)", re.I
)

BASE = Path(__file__).resolve().parent
LOCAL = BASE / ".local"
ROOT = LOCAL / "queue"
EXCHANGE = LOCAL / "exchange"


def windows_path(path):
    if sys.platform == "win32":
        return str(path)
    if sys.platform != "linux":
        raise RuntimeError("Use Windows or Linux with Wine.")
    return "Z:" + str(path).replace("/", "\\")


def path_for(path, suffixes, output=False):
    f = Path(path).expanduser()
    if not f.is_absolute() or ".." in f.parts or not f.is_relative_to(EXCHANGE):
        raise ValueError("Use an absolute path inside .local/exchange")
    if f.is_symlink():
        raise ValueError("Use an absolute path without a symlink filename")
    if os.name == "nt" and (len(f.drive) != 2 or ":" in str(f)[2:]):
        raise ValueError("Use a local drive path")
    f = f.resolve()
    if (
        not f.is_relative_to(EXCHANGE) or EXCHANGE.resolve() != EXCHANGE
        or f.suffix.lower() not in suffixes
        or any(
            any(ord(c) < 32 or c in '\\:*?"<>|' for c in part)
            or part.endswith((" ", "."))
            or RESERVED.match(part)
            for part in f.parts[1:]
        )
        or len(windows_path(f)) > 230
    ):
        raise ValueError(
            "Use a Windows-compatible path under your home folder ending in "
            + str(list(suffixes))
        )
    if output:
        if not f.parent.is_dir() or f.exists():
            raise ValueError("Choose a new file in an existing folder")
        for sibling in f.parent.iterdir():
            if sibling.name.casefold() == f.name.casefold() or (
                f.suffix.lower() == ".obj"
                and sibling.stem.casefold() == f.stem.casefold()
            ):
                raise ValueError("Use a unique basename to avoid overwriting files")
    elif not f.is_file():
        raise ValueError("Input missing")
    return f, windows_path(f)
