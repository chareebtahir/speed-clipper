import ctypes
import time
from pathlib import Path

ctypes.windll.user32.SetProcessDPIAware()
import importlib.util

spec = importlib.util.spec_from_file_location("w", r"D:\speed-clipper\scripts\watch_studio_upload.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
hwnd = 2295328
m.focus(hwnd)
m.click(900, 600)
time.sleep(0.2)
m.user32.mouse_event.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_int, ctypes.c_size_t]
m.user32.SetCursorPos(900, 600)
m.user32.mouse_event(0x0800, 0, 0, -120, 0)
time.sleep(0.4)
items = m.controls(hwnd)
lines = []
for it in items:
    name = (it.get("name") or "")
    low = name.lower()
    if any(k in low for k in ("schedule", "date", "time", "public", "private", "save", "publish", "am", "pm", "gmt")):
        lines.append(f"{it['type']} {it['x']} {it['y']} {it['w']} {it['h']} {name[:110]}")
Path(r"D:\speed-clipper\output\visibility_controls.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
