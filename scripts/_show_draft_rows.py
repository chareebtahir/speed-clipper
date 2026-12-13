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
for _ in range(4):
    ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.25)
time.sleep(0.5)
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    if "clip 0" in name.lower() and 300 < item.get("y", 0) < 900:
        lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {name[:140]}")
out = Path(__file__).resolve().parents[1] / "output" / "top_rows.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
