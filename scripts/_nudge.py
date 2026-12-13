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


def ypos(label: str) -> str:
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").lower()
        if name.startswith("video thumbnail:") and label in name:
            return f"{item.get('y')}"
    return "absent"


print("before", ypos("clip 14"), flush=True)
ui.user32.SetCursorPos(900, 640)
for _ in range(8):
    ui.user32.mouse_event(0x0800, 0, 0, 360, 0)
    time.sleep(0.15)
time.sleep(0.4)
print("after", ypos("clip 14"), flush=True)
