"""Scroll until a draft title is in the visible list."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

want = sys.argv[1].lower()
hwnd = s.studio_hwnd()
ui.focus(hwnd)
ui.user32.mouse_event.argtypes = [
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_int,
    __import__("ctypes").c_size_t,
]
found = None
for step in range(30):
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").lower()
        if name.startswith("video thumbnail:") and want in name and 450 < item.get("y", 0) < 760:
            found = item
            break
    if found:
        break
    ui.user32.SetCursorPos(900, 640)
    ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.25)
print("found" if found else "missing", found)
