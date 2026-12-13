"""Switch to Basic info and fill description + keywords."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _seo_channel import DESCRIPTION, KEYWORDS

hwnd = None
for handle, title, _cls in ui._windows():
    if "customization" in title.lower() and "Chrome" in title:
        hwnd = handle
        break
ui.focus(hwnd)
time.sleep(0.5)

# Click Basic info in the left rail if present
clicked = False
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip().lower()
    if name in {"basic info", "basic information"} and 250 < item.get("y", 0) < 700:
        ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
        clicked = True
        time.sleep(1.5)
        break
if not clicked:
    # Sometimes it's a Text or TreeItem
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if "basic info" in name and item.get("x", 0) < 750 and 250 < item.get("y", 0) < 800:
            ui.click(item["x"] + 10, item["y"] + 10)
            clicked = True
            time.sleep(1.5)
            break
print("basic clicked", clicked)

ui.user32.mouse_event.argtypes = [
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_int,
    __import__("ctypes").c_size_t,
]

# Dump after click
items = ui.controls(hwnd)
lines = []
for item in items:
    name = item.get("name") or ""
    if item.get("type") in {"Edit", "Button", "Text", "TabItem", "TreeItem", "ListItem"} and 200 < item.get("y", 0) < 950:
        if any(k in name.lower() for k in ("basic", "brand", "advanced", "description", "keyword", "name", "handle", "publish", "tell viewers")):
            lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} | {name[:120]}")
Path(r"D:\speed-clipper\output\seo_basic.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines) or "no matches")

# Scroll content until description edit is on screen
desc = None
for _ in range(10):
    items = ui.controls(hwnd)
    for item in items:
        name = (item.get("name") or "").lower()
        if item.get("type") == "Edit" and "tell viewers about your channel" in name:
            desc = item
            break
    if desc and 280 < desc.get("y", 0) < 720:
        break
    ui.user32.SetCursorPos(900, 600)
    if desc and desc.get("y", 0) >= 720:
        ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    else:
        ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.3)
    desc = None
print("desc", desc)
if not desc:
    raise SystemExit("no description")
ui.fill_control(hwnd, desc, DESCRIPTION)
time.sleep(0.4)

# Keywords further down
for _ in range(8):
    items = ui.controls(hwnd)
    kw = None
    for item in items:
        name = (item.get("name") or "").lower()
        if item.get("type") == "Edit" and ("keyword" in name or "enter a keyword" in name):
            kw = item
            break
    if kw and 280 < kw.get("y", 0) < 800:
        ui.fill_control(hwnd, kw, KEYWORDS)
        time.sleep(0.2)
        ui._tap(ui.VK_RETURN)
        print("keywords filled", kw)
        break
    ui.user32.SetCursorPos(900, 600)
    ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.3)
else:
    print("keywords missing")

pub = None
for item in ui.controls(hwnd):
    if item.get("type") == "Button" and (item.get("name") or "").lower() == "publish" and 200 < item.get("y", 0) < 500:
        pub = item
        break
print("publish", pub)
if pub:
    ui.click(pub["x"] + pub["w"] // 2, pub["y"] + pub["h"] // 2)
    time.sleep(2)
    print("published")
