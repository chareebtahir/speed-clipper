import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

want = sys.argv[1].lower()
hwnd = s.studio_hwnd()
ui.focus(hwnd)
hit = None
for item in ui.controls(hwnd):
    name = (item.get("name") or "").lower()
    if name.startswith("video thumbnail: " + want) and 400 < item.get("y", 0) < 800:
        hit = item
        break
print("hit", hit)
if not hit:
    raise SystemExit(1)
ui.click(hit["x"] + 180, hit["y"] + 28)
time.sleep(2.2)
print("clicked")
