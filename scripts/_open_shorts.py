import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
time.sleep(0.3)
item = None
for candidate in ui.controls(hwnd):
    name = (candidate.get("name") or "").strip().lower()
    if candidate.get("type") == "TabItem" and name == "shorts" and 250 < candidate.get("y", 0) < 520:
        item = candidate
        break
print("shorts", item)
if item:
    s._click_item(item)
    time.sleep(1.5)
print("clicked")
