import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
import schedule_approved as s
from _studio_helpers import studio

hwnd = studio()
ui.focus(hwnd)
ctypes.windll.user32.ShowWindow(hwnd, 3)
time.sleep(0.3)

for it in ui.controls(hwnd):
    if it.get("type") == "TabItem" and (it.get("name") or "").lower() == "visibility":
        s._click_item(it)
        time.sleep(1.0)
        break

ui.user32.SetCursorPos(700, 550)
for _ in range(6):
    ui.user32.mouse_event(0x0800, 0, 0, -360, 0)
    time.sleep(0.15)

items = ui.controls(hwnd)
sched = expand = None
for it in items:
    n = (it.get("name") or "").strip()
    if n.lower() == "schedule" and it.get("type") == "Text":
        sched = it
    if n.lower() == "click to expand" and it.get("type") == "Button":
        expand = it
print("sched", sched)
print("expand", expand)

if sched:
    ui.click(sched["x"] + 25, sched["y"] + max(sched.get("h", 16) // 2, 8))
    time.sleep(1.2)

if expand:
    for it in ui.controls(hwnd):
        if (it.get("name") or "").lower() == "click to expand":
            expand = it
            break
    ui.click(expand["x"] + expand["w"] // 2, expand["y"] + expand["h"] // 2)
    time.sleep(1.5)

for it in ui.controls(hwnd):
    n = (it.get("name") or "")[:80]
    t = it.get("type")
    y = it.get("y", 0)
    if t in ("Button", "Edit", "RadioButton") or any(
        k in n.lower()
        for k in ("schedule", "date", "time", "dec", "jan", "202", "pm", "am", "expand", "publish")
    ):
        if 150 < y < 1000:
            print(f"{t:12} y={y:4} x={it.get('x'):4} {n}")
