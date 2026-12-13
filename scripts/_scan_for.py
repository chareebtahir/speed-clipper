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
for direction in (480, -480):
    for step in range(10):
        for _ in range(3):
            ui.user32.mouse_event(0x0800, 0, 0, direction, 0)
            time.sleep(0.05)
        time.sleep(0.3)
        hits = []
        for item in ui.controls(hwnd):
            name = item.get("name") or ""
            if "clip 1" in name.lower() and "thumbnail" in name.lower():
                hits.append(f"{item.get('y')}:{name[18:40]}")
        print(direction, step, hits[:6], flush=True)
        if any("clip 14" in hit for hit in hits):
            raise SystemExit(0)
print("not found")
