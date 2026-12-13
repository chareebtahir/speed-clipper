"""Click first Scheduled visibility cell and dump the popover."""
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
hwnd = studio()
for it in ui.controls(hwnd):
    if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("shorts"):
        ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
        time.sleep(1.2)
        break

# click first Scheduled dataitem
for it in ui.controls(hwnd):
    n = (it.get("name") or "").strip().lower()
    y = it.get("y", 0)
    if it.get("type") == "DataItem" and n == "scheduled" and 500 < y < 700:
        print("click scheduled", it.get("x"), y)
        ui.click(it["x"] + 40, y + 15)
        time.sleep(1.2)
        break

for it in ui.controls(studio()):
    n = (it.get("name") or "")[:80]
    low = n.lower()
    if any(k in low for k in ("public", "private", "unlisted", "schedule", "save", "done", "visibility", "publish")):
        print(it.get("type"), it.get("y"), it.get("x"), n)
