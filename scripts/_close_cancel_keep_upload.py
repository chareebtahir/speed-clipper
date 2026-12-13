"""Dismiss Cancel upload dialog via Close (keep the upload)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

hwnd = studio()
ui.focus(hwnd)
for it in ui.controls(hwnd):
    n = (it.get("name") or "").strip().lower()
    if it.get("type") == "Button" and n == "close" and 400 < it.get("y", 0) < 950:
        print("click Close", it.get("x"), it.get("y"))
        ui.click(it["x"] + it.get("w", 40) // 2, it["y"] + 10)
        time.sleep(1.0)
        break
else:
    print("no Close button")
    for it in ui.controls(hwnd):
        n = it.get("name") or ""
        if any(k in n.lower() for k in ("cancel", "close", "upload", "leave")):
            print(it.get("type"), it.get("y"), n[:80])
