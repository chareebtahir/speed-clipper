"""Dump Shorts list rows + nearby visibility labels."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

SHORTS = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"


def goto():
    hwnd = studio()
    ui.focus(hwnd)
    ui.set_clipboard(SHORTS)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(SHORTS)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.5)
    hwnd = studio()
    for it in ui.controls(hwnd):
        if it.get("type") == "TabItem" and (it.get("name") or "").strip().lower() == "shorts":
            ui.click(it["x"] + 30, it["y"] + 15)
            time.sleep(1.5)
            break
    return studio()


hwnd = goto()
print("title", next((t for h, t, _ in ui._windows() if h == hwnd), "?"))
items = ui.controls(hwnd)
print("controls", len(items))
# filter / visibility chips
for it in items:
    n = it.get("name") or ""
    low = n.lower()
    if it.get("y", 0) < 650 and any(
        k in low for k in ("filter", "visibility", "draft", "private", "public", "scheduled", "shorts", "videos")
    ):
        print(f"TOP {it.get('type'):10} y={it.get('y'):4} x={it.get('x'):4} {n[:80]}")

rows = []
for it in items:
    n = it.get("name") or ""
    if it.get("type") != "DataItem" or not n.lower().startswith("select "):
        continue
    title = n[7:]
    y = it.get("y", 0)
    nearby_parts = []
    for x in items:
        xn = (x.get("name") or "").strip()
        if not xn:
            continue
        if abs(x.get("y", 0) - y) < 60 and x is not it:
            nearby_parts.append(f"{x.get('type')}:{xn}")
    nearby = " | ".join(nearby_parts[:12])
    print(f"ROW y={y:4} {title[:70]}")
    print(f"   {nearby[:200]}")
    rows.append(title)

print("row_count", len(rows))
# count visibility dataitems
vis = {}
for it in items:
    n = (it.get("name") or "").strip().lower()
    if it.get("type") == "DataItem" and n in {"public", "private", "draft", "scheduled", "unlisted"}:
        vis[n] = vis.get(n, 0) + 1
print("visibility_cells", vis)
