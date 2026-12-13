import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

hwnd = studio()
ui.focus(hwnd)
row_y = 736
ui.user32.SetCursorPos(900, row_y + 20)
time.sleep(1.0)
for it in ui.controls(hwnd):
    if abs(it.get("y", 0) - row_y) < 70:
        name = (it.get("name") or "")[:70]
        print(f"{it.get('type'):12} x={it.get('x'):4} w={it.get('w'):4} {name}")

for x in (980, 1020, 1060, 1100, 1140, 1180):
    ui.focus(studio())
    ui.user32.SetCursorPos(900, row_y + 20)
    time.sleep(0.4)
    ui.click(x, row_y + 20)
    time.sleep(1.8)
    for h, t, _c in ui._windows():
        if h == studio() if False else h:
            pass
    title = None
    hwnd = studio()
    for h, t, _c in ui._windows():
        if h == hwnd:
            title = t
            break
    print("via", x, "->", (title or "")[:90])
    if title and ("details" in title.lower() or "/edit" in title.lower() or "video details" in title.lower()):
        print("OPENED")
        break
    # check address bar content via controls name sometimes includes url in document
    for it in ui.controls(hwnd):
        n = it.get("name") or ""
        if "studio.youtube.com/video/" in n.lower():
            print("url-ish", n[:100])
            break
else:
    print("no open")
