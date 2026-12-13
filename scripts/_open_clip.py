"""Scroll the Shorts list until a draft title is on screen, then open it."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

want = sys.argv[1] if len(sys.argv) > 1 else "clip 04"
hwnd = s.studio_hwnd()
ui.focus(hwnd)
ui.user32.mouse_event.argtypes = [
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_int,
    __import__("ctypes").c_size_t,
]
hit = None
for _ in range(14):
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip()
        if name.lower() == want.lower() and 480 < item.get("y", 0) < 760 and item.get("x", 0) > 600:
            hit = item
            break
    if hit:
        break
    ui.user32.SetCursorPos(900, 640)
    ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.35)
print("hit", hit)
if not hit:
    raise SystemExit(1)
ui.click(hit["x"] + 20, hit["y"] + hit["h"] // 2)
time.sleep(2)
print("opened")
