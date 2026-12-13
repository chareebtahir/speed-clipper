"""Deep probe Draft Shorts/Videos for Edit draft buttons and titles."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

CHANNEL = ui.CHANNEL_ID


def goto(url: str) -> int:
    hwnd = studio()
    ui.focus(hwnd)
    ui.user32.ShowWindow(hwnd, 3)
    time.sleep(0.2)
    ui.set_clipboard(url)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(url)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.8)
    return studio()


def probe(label: str, url: str) -> None:
    hwnd = goto(url)
    print(f"\n=== {label} title={next((t for h,t,_ in ui._windows() if h==hwnd), '?')[:60]}")
    items = ui.controls(hwnd)
    edits = [it for it in items if (it.get("name") or "").strip().lower() == "edit draft"]
    print("edit_draft_buttons", len(edits))
    for it in edits[:15]:
        y = it.get("y", 0)
        nearby = []
        for x in items:
            n = x.get("name") or ""
            if abs(x.get("y", 0) - y) < 55 and n:
                nearby.append(f"{x.get('type')}:{n[:50]}")
        print(f"  y={y} x={it.get('x')} :: {' | '.join(nearby[:8])}")
    # any dataitem select
    sels = [it for it in items if it.get("type") == "DataItem" and (it.get("name") or "").lower().startswith("select ")]
    print("select_rows", len(sels))
    for it in sels[:12]:
        print(" ", (it.get("name") or "")[7:80])
    # visibility cells
    for name in ("draft", "private", "scheduled", "public"):
        c = sum(
            1
            for it in items
            if it.get("type") == "DataItem" and (it.get("name") or "").strip().lower() == name
        )
        print(f"vis_cell_{name}={c}")


def main() -> int:
    draft = f'https://studio.youtube.com/channel/{CHANNEL}/videos/short?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22DRAFT%22%5D%7D%5D'
    draft_vid = f'https://studio.youtube.com/channel/{CHANNEL}/videos/upload?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22DRAFT%22%5D%7D%5D'
    sched = f'https://studio.youtube.com/channel/{CHANNEL}/videos/short?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22SCHEDULED%22%5D%7D%5D'
    priv = f'https://studio.youtube.com/channel/{CHANNEL}/videos/short?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22PRIVATE%22%5D%7D%5D'
    probe("SHORTS_DRAFT", draft)
    probe("VIDEOS_DRAFT", draft_vid)
    probe("SHORTS_SCHEDULED", sched)
    probe("SHORTS_PRIVATE", priv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
