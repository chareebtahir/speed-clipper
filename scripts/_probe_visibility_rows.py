"""Probe Studio for draft/private/scheduled Shorts rows."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

hwnd = studio()
print("hwnd", hwnd)
keys = (
    "draft",
    "private",
    "scheduled",
    "public",
    "visibility",
    "filter",
    "shorts",
    "select speed",
    "select clip",
    "processing",
    "abandoned",
    "edit draft",
)
for it in ui.controls(hwnd):
    n = it.get("name") or ""
    t = it.get("type")
    low = n.lower()
    if t not in ("DataItem", "TabItem", "Button", "RadioButton", "Text", "MenuItem"):
        continue
    if not any(k in low for k in keys):
        continue
    print(f"{t:12} y={it.get('y', 0):4} x={it.get('x', 0):4} {n[:100]}")
