import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
for step in range(3):
    items = ui.controls(hwnd)
    nxt = None
    for item in items:
        if item.get("type") == "Button" and (item.get("name") or "").strip().lower() == "next" and 400 < item.get("y", 0) < 900:
            nxt = item
            break
    if not nxt:
        print("no next at step", step)
        break
    print("next", nxt)
    s._click_item(nxt)
    time.sleep(1.2)
print("done stepping")
