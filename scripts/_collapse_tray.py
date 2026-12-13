import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

hwnd = None
for handle, title, _cls in ui._windows():
    if "YouTube Studio" in title and "Google Chrome" in title:
        hwnd = handle
        break
ui.focus(hwnd)
items = ui.controls(hwnd)
bar = None
for item in items:
    name = (item.get("name") or "").lower()
    if item.get("type") == "Button" and (name.startswith("upload") and item.get("h", 99) < 60):
        bar = item
        break
print("bar", bar)
if bar:
    ui.click(bar["x"] + bar["w"] - 16, bar["y"] + bar["h"] // 2)
    time.sleep(0.8)
left = [item.get("name") for item in ui.controls(hwnd) if (item.get("name") or "").startswith("clip_")]
print("still listed", left)
