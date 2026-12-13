"""Probe current Studio window for visibility/schedule controls."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

hwnd = studio()
print("title", next((t for h, t, _ in ui._windows() if h == hwnd), "?"))
keys = (
    "visibility",
    "schedule",
    "public",
    "private",
    "unlisted",
    "save",
    "publish",
    "done",
    "next",
    "date",
    "time",
    "edit",
    "hugs",
)
for it in ui.controls(hwnd):
    n = it.get("name") or ""
    low = n.lower()
    t = it.get("type")
    if any(k in low for k in keys) or t in {"RadioButton", "ComboBox"}:
        print(
            f"{t:12} y={it.get('y', 0):4} x={it.get('x', 0):4} "
            f"w={it.get('w', 0):3} {n[:90]}".encode("ascii", "replace").decode("ascii")
        )
