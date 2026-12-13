"""Fill the already-open Channel customization page."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _seo_channel import DESCRIPTION, KEYWORDS

hwnd = s.studio_hwnd()
if not hwnd:
    for handle, title, _cls in ui._windows():
        if "customization" in title.lower() and "Chrome" in title:
            hwnd = handle
            break
ui.focus(hwnd)
time.sleep(1)
items = ui.controls(hwnd)
lines = [
    f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {item.get('name')}"
    for item in items
    if item.get("type") in {"Edit", "Button", "Text", "ComboBox"} and 80 < item.get("y", 0) < 950
]
Path(r"D:\speed-clipper\output\seo_form.txt").write_text("\n".join(lines), encoding="utf-8")
print(f"wrote {len(lines)} controls")

desc = ui.find_control(items, "tell viewers about your channel", type_name="Edit")
if not desc:
    desc = ui.find_control(items, "description", type_name="Edit")
print("desc", desc)
if desc:
    ui.fill_control(hwnd, desc, DESCRIPTION)
    time.sleep(0.5)

# scroll for keywords
ui.user32.mouse_event.argtypes = [
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_int,
    __import__("ctypes").c_size_t,
]
ui.user32.SetCursorPos(900, 600)
for _ in range(4):
    ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.25)
items = ui.controls(hwnd)
kw = ui.find_control(items, "enter a keyword", type_name="Edit") or ui.find_control(
    items, "keywords", type_name="Edit"
)
print("kw", kw)
if kw:
    ui.fill_control(hwnd, kw, KEYWORDS)
    time.sleep(0.2)
    ui._tap(ui.VK_RETURN)

pub = ui.find_control(ui.controls(hwnd), "publish", type_name="Button")
print("publish", pub)
if pub and 100 < pub.get("y", 0) < 950:
    ui.click(pub["x"] + pub["w"] // 2, pub["y"] + pub["h"] // 2)
    time.sleep(2)
    print("published")
else:
    print("no publish button on screen")
