"""ZBrush UI callbacks only enqueue work. Blender services it outside ZBrush."""

import json
import time
import uuid
from pathlib import Path
from zbrush import commands as z

ROOT = Path(__file__).resolve().parent / ".local" / "exchange" / "blender"
MENU = "Zplugin:Blender Link"
BUTTONS = {
    "Send to Blender": "receive",
    "Get from Blender": "return",
    "Get Selected": "send",
}


def enqueue(item):
    if ROOT.resolve() != ROOT:
        return
    try:
        now = time.time()
        peer = json.loads((ROOT / "blender.json").read_bytes())
        if abs(now - peer["time"]) > 6:
            raise ValueError
        tmp = ROOT / uuid.uuid4().hex
        with tmp.open("x") as f:
            json.dump(
                dict(
                    instance=peer["instance"],
                    until=now + 5,
                    uid=z.get_subtool_id(),
                    action=BUTTONS[item.split(":")[-1]],
                ),
                f,
            )
        tmp.replace(ROOT / "button.json")
    except (OSError, ValueError, KeyError):
        if hasattr(z, "set_notebar_text"):
            z.set_notebar_text("Open Blender with Blender Link enabled first.")


def install():
    if not z.exists(MENU):
        z.add_subpalette(MENU)
    tips = {
        "Send to Blender": "Send this subdivision to a new collection in the open Blender window.",
        "Get from Blender": "Return visible meshes from the linked collection. Hide the source after verification.",
        "Get Selected": "Add selected Blender meshes as one new subtool. Keep the active subtool visible.",
    }
    for name in BUTTONS:
        path = MENU + ":" + name
        if not z.exists(path):
            z.add_button(
                path,
                tips[name],
                enqueue,
            )
    return all(z.exists(MENU + ":" + name) for name in BUTTONS)
