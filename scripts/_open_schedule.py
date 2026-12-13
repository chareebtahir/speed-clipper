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
items = m.controls(hwnd)
sched = m.find_control(items, "schedule")
print("schedule", sched)
if sched:
    m.click(sched["x"] + 20, sched["y"] + sched["h"] // 2)
    time.sleep(0.8)
items = m.controls(hwnd)
lines = []
for it in items:
    name = it.get("name") or ""
    low = name.lower()
    if any(k in low for k in ("schedule", "date", "time", "am", "pm", "gmt", "nov", "save", "publish", "2026", "hour")):
        lines.append(f"{it['type']} {it['x']} {it['y']} {it['w']} {it['h']} {name[:120]}")
Path(r"D:\speed-clipper\output\schedule_fields.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
