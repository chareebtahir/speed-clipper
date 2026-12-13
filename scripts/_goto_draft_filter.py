"""Open Shorts list filtered to Draft and print rows."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

FILTERS = [
    (
        "DRAFT",
        'https://studio.youtube.com/channel/'
        + ui.CHANNEL_ID
        + '/videos/short?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22DRAFT%22%5D%7D%5D',
    ),
    (
        "PRIVATE",
        'https://studio.youtube.com/channel/'
        + ui.CHANNEL_ID
        + '/videos/short?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22PRIVATE%22%5D%7D%5D',
    ),
    (
        "SCHEDULED",
        'https://studio.youtube.com/channel/'
        + ui.CHANNEL_ID
        + '/videos/short?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22SCHEDULED%22%5D%7D%5D',
    ),
]


def goto(url: str) -> int:
    hwnd = studio()
    ui.focus(hwnd)
    ui.set_clipboard(url)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(url)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.8)
    return studio()


def rows(hwnd: int) -> list[str]:
    out = []
    for it in ui.controls(hwnd):
        n = it.get("name") or ""
        if it.get("type") == "DataItem" and n.lower().startswith("select "):
            out.append(n[7:90])
    return out


def main() -> int:
    for label, url in FILTERS:
        hwnd = goto(url)
        r = rows(hwnd)
        print(f"=== {label} count={len(r)}")
        for line in r[:25]:
            print(" ", line.encode("ascii", "replace").decode("ascii"))
        # empty-state hints
        for it in ui.controls(hwnd):
            n = (it.get("name") or "").lower()
            if any(k in n for k in ("no content", "nothing", "try adjusting", "no videos", "draft")):
                print(" hint:", (it.get("name") or "")[:100])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
