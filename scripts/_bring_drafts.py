import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
ui.user32.mouse_event.argtypes = [
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_int,
    __import__("ctypes").c_size_t,
]
ui.user32.SetCursorPos(900, 640)
for _ in range(3):
    ui.user32.mouse_event(0x0800, 0, 0, 480, 0)
    time.sleep(0.1)
time.sleep(0.5)
lines = []
for item in ui.controls(hwnd):
    name = (item.get("name") or "").lower()
    if name.startswith("video thumbnail: clip 1") and -100 < item.get("y", 0) < 1000:
        lines.append(f"{item.get('y')} | {item.get('name')[:80]}")
print("\n".join(lines) or "none")
