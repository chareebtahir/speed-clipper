"""Publish the top Scheduled Short to Public (debug + reliable)."""
from __future__ import annotations

import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

SHORTS = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"


def dump(tag: str):
    lines = []
    for it in ui.controls(studio()):
        n = (it.get("name") or "")[:90]
        lines.append(f"{it.get('type'):12} y={it.get('y'):4} x={it.get('x'):4} {n}")
    path = Path(__file__).resolve().parents[1] / "output" / f"pub_{tag}.txt"
    path.write_text("\n".join(lines), encoding="utf-8")
    print("dumped", path.name, len(lines), flush=True)


hwnd = studio()
ui.focus(hwnd)
ctypes.windll.user32.ShowWindow(hwnd, 3)
ui.set_clipboard(SHORTS)
ui.hotkey(ui.VK_CONTROL, ui.VK_L)
time.sleep(0.15)
ui.hotkey(ui.VK_CONTROL, ui.VK_A)
ui.paste_text(SHORTS)
ui._tap(ui.VK_RETURN)
time.sleep(3.2)
hwnd = studio()
ui.focus(hwnd)
for it in ui.controls(hwnd):
    if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("shorts"):
        ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
        time.sleep(1.3)
        break

# Find top Scheduled cell with x around visibility column
cell = None
for it in ui.controls(hwnd):
    n = (it.get("name") or "").strip().lower()
    y = it.get("y", 0)
    x = it.get("x", 0)
    if it.get("type") == "DataItem" and n == "scheduled" and 500 < y < 700 and x > 1100:
        cell = it
        print("cell", x, y, flush=True)
        break
if not cell:
    raise SystemExit("no scheduled cell")

ui.click(cell["x"] + 50, cell["y"] + 18)
time.sleep(1.3)
dump("after_sched_click")

# Find Save or publish
found = False
for it in ui.controls(studio()):
    n = (it.get("name") or "").lower()
    if "save or publish" in n:
        print("menu", it.get("type"), it.get("x"), it.get("y"), flush=True)
        ui.click(it["x"] + 60, it["y"] + 12)
        time.sleep(1.0)
        found = True
        break
if not found:
    # try Click to expand near dialog
    for it in ui.controls(studio()):
        n = (it.get("name") or "").lower()
        if n == "click to expand" and 500 < it.get("y", 0) < 700:
            print("expand", it.get("x"), it.get("y"), flush=True)
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            time.sleep(1.0)
            found = True
            break

dump("after_menu")
for it in ui.controls(studio()):
    n = (it.get("name") or "")[:70]
    if it.get("type") in {"RadioButton", "Button"} or "public" in n.lower() or "save" in n.lower():
        if 400 < it.get("y", 0) < 980:
            print(it.get("type"), it.get("y"), it.get("x"), n, flush=True)

# Public + Publish (button label becomes Publish after Public is selected)
for it in ui.controls(studio()):
    if it.get("type") == "RadioButton" and (it.get("name") or "").lower() == "public":
        ui.click(it["x"] + 14, it["y"] + it["h"] // 2)
        print("clicked public", flush=True)
        time.sleep(0.9)
        break
clicked = False
for prefer in ("publish", "save"):
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == prefer and it.get("x", 0) > 1600 and it.get("y", 0) > 750:
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            print(f"clicked {prefer}", flush=True)
            time.sleep(1.8)
            clicked = True
            break
    if clicked:
        break
# confirm dialog
for it in ui.controls(studio()):
    n = (it.get("name") or "").strip().lower()
    if it.get("type") == "Button" and n == "publish" and 700 < it.get("y", 0) < 1000:
        ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
        print("confirm publish", flush=True)
        time.sleep(1.2)
        break
print("done", flush=True)
