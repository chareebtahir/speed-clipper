"""Probe Studio window controls for upload/title blockers."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

print("windows:")
for h, t, _c in ui._windows():
    low = (t or "").lower()
    if "chrome" in low or "studio" in low:
        print(h, (t or "")[:110])

try:
    hwnd = studio()
except Exception as exc:
    print("studio err", exc)
    raise SystemExit(1)

print("studio", hwnd, next((t for h, t, _ in ui._windows() if h == hwnd), "?"))
ui.focus(hwnd)
keys = (
    "select",
    "title",
    "schedule",
    "public",
    "private",
    "upload",
    "next",
    "save",
    "add a title",
    "tell viewers",
    "leave",
    "cancel",
    "processing",
    "checks",
    "visibility",
    "got it",
    "close",
)
for it in ui.controls(hwnd):
    n = it.get("name") or ""
    low = n.lower()
    if any(k in low for k in keys) or it.get("type") in {"Edit", "RadioButton"}:
        print(
            f"{it.get('type'):12} y={it.get('y', 0):4} x={it.get('x', 0):4} "
            f"{n[:90]}".encode("ascii", "replace").decode("ascii")
        )
