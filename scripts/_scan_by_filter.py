"""Type into Studio Filter box and list matching rows."""
from __future__ import annotations

import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

CONTENT = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/upload"


def go(tab: str = "shorts"):
    hwnd = studio()
    ui.focus(hwnd)
    ctypes.windll.user32.ShowWindow(hwnd, 3)
    ui.set_clipboard(CONTENT)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(CONTENT)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.0)
    hwnd = studio()
    for it in ui.controls(hwnd):
        if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith(tab):
            ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
            time.sleep(1.3)
            break
    return studio()


def set_filter(hwnd, text: str):
    box = None
    for it in ui.controls(hwnd):
        if it.get("type") == "Edit" and (it.get("name") or "").lower() == "filter" and 350 < it.get("y", 0) < 480:
            box = it
            break
    if not box:
        raise RuntimeError("Filter box missing")
    ui.click(box["x"] + 40, box["y"] + box["h"] // 2)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui._tap(ui.VK_DELETE)
    if text:
        ui.paste_text(text)
    time.sleep(1.5)
    return studio()


def list_rows(hwnd, limit=30):
    items = ui.controls(hwnd)
    rows = []
    for it in items:
        n = it.get("name") or ""
        if it.get("type") != "DataItem" or not n.lower().startswith("select "):
            continue
        y = it.get("y", 0)
        if y < 500 or y > 1700:
            continue
        nearby = [x for x in items if abs(x.get("y", 0) - y) < 35]
        bits = " | ".join((x.get("name") or "")[:60] for x in nearby if x.get("type") == "DataItem")
        rows.append((y, n[7:85], bits))
    for y, title, bits in rows[:limit]:
        print(f"y={y} | {title}")
        print(f"     {bits[:180]}")
    print(f"count={len(rows)}")
    return rows


def main():
    for tab in ("shorts", "videos"):
        print(f"\n######## TAB {tab} ########")
        for q in ("draft", "private", "abandoned", ""):
            hwnd = go(tab if tab != "videos" else "videos")
            # videos tab name
            if tab == "videos":
                for it in ui.controls(hwnd):
                    if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("videos"):
                        ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
                        time.sleep(1.2)
                        break
            hwnd = studio()
            print(f"\n-- filter={q!r} --")
            set_filter(hwnd, q)
            list_rows(studio())


if __name__ == "__main__":
    main()
