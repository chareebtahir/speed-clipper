"""Open details for first Speed Short needing description; dump title fields."""
from __future__ import annotations

import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

SHORTS = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"

hwnd = studio()
ui.focus(hwnd)
ctypes.windll.user32.ShowWindow(hwnd, 3)
ui.set_clipboard(SHORTS)
ui.hotkey(ui.VK_CONTROL, ui.VK_L)
time.sleep(0.15)
ui.hotkey(ui.VK_CONTROL, ui.VK_A)
ui.paste_text(SHORTS)
ui._tap(ui.VK_RETURN)
time.sleep(3.0)
for it in ui.controls(studio()):
    if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("shorts"):
        ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
        time.sleep(1.2)
        break

# Find Add description control
target = None
for it in ui.controls(studio()):
    n = (it.get("name") or "").lower()
    y = it.get("y", 0)
    if "add description" in n and 500 < y < 1200:
        print("found add description", it.get("type"), it.get("x"), y, (it.get("name") or "")[:80])
        target = it
        break

if not target:
    # hover row and look for Details
    for it in ui.controls(studio()):
        n = it.get("name") or ""
        if it.get("type") == "DataItem" and n.lower().startswith("select speed") and 500 < it.get("y", 0) < 900:
            print("hover row", n[:60], it.get("y"))
            ui.click(it["x"] + 220, it["y"] + 18)
            time.sleep(0.4)
            break
else:
    ui.click(target["x"] + 40, target["y"] + 8)
    time.sleep(2.5)

print("after open:")
for h, t, c in ui._windows():
    if "chrome" in (t or "").lower() and "studio" in (t or "").lower():
        print("win", t[:90])

for it in ui.controls(studio()):
    n = (it.get("name") or "")[:80]
    t = it.get("type")
    y = it.get("y", 0)
    if t == "Edit" and 150 < y < 1000:
        print("Edit", y, it.get("x"), n)
    if t in ("Edit", "Button") and any(k in n.lower() for k in ("title", "desc", "save", "tell viewers", "add a title")):
        print(t, y, it.get("x"), n)
