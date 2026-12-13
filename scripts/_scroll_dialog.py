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
ui.user32.SetCursorPos(800, 640)
for _ in range(2):
    ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.3)
lines = []
for item in ui.controls(hwnd):
    name = (item.get("name") or "").lower()
    if any(key in name for key in ("kid", "made for", "show more", "tag", "add a title", "tell viewers")):
        if -200 < item.get("y", 0) < 1100:
            lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {item.get('name')}")
out = Path(__file__).resolve().parents[1] / "output" / "after_scroll.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines) or "none")
