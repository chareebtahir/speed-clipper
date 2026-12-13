"""Open Studio content Visibility filter → Draft / Private and list matches."""
from __future__ import annotations

import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

CONTENT = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/upload"


def dump(tag: str):
    hwnd = studio()
    path = Path(__file__).resolve().parents[1] / "output" / f"filter_{tag}.txt"
    lines = []
    for it in ui.controls(hwnd):
        n = (it.get("name") or "")[:100]
        lines.append(f"{it.get('type'):12} y={it.get('y'):4} x={it.get('x'):4} {n}")
    path.write_text("\n".join(lines), encoding="utf-8")
    print("dumped", path.name, len(lines))


def main():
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

    # Shorts
    for it in ui.controls(hwnd):
        if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("shorts"):
            ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
            time.sleep(1.2)
            break

    # Look for filter controls
    print("--- filter-ish controls ---")
    for it in ui.controls(hwnd):
        n = (it.get("name") or "")
        low = n.lower()
        y = it.get("y", 0)
        if 400 < y < 580 and any(k in low for k in ("filter", "visibility", "draft", "private", "public", "scheduled")):
            print(it.get("type"), y, it.get("x"), n[:80])

    # Click the filter button (funnel) if present
    clicked = False
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").lower()
        y = it.get("y", 0)
        if 400 < y < 560 and it.get("type") == "Button" and ("filter" in n or n in {"filters"}):
            print("click filter", n, it.get("x"), y)
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            clicked = True
            time.sleep(1.0)
            break
    if not clicked:
        # Try visibility column header / chip
        for it in ui.controls(hwnd):
            n = (it.get("name") or "").strip().lower()
            y = it.get("y", 0)
            if 450 < y < 560 and "visibility" in n:
                print("click visibility", n, it.get("x"), y)
                ui.click(it["x"] + 10, it["y"] + 10)
                clicked = True
                time.sleep(1.0)
                break

    dump("after_filter_click")
    print("--- menu options ---")
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").strip()
        low = n.lower()
        if low in {"draft", "private", "public", "unlisted", "scheduled", "apply", "reset", "visibility"} or (
            it.get("type") in {"CheckBox", "MenuItem", "ListItem"} and any(k in low for k in ("draft", "private", "public"))
        ):
            print(it.get("type"), it.get("y"), it.get("x"), n)


if __name__ == "__main__":
    main()
