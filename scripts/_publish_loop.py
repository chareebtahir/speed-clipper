"""Tight loop: Scheduled → Save or publish → Public → Publish for all Shorts."""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

ROOT = Path(__file__).resolve().parents[1]
SHORTS = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"
user32 = ctypes.windll.user32


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def focus() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    user32.ShowWindow(hwnd, 3)
    time.sleep(0.2)
    return studio()


def goto_shorts() -> None:
    focus()
    ui.set_clipboard(SHORTS)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(SHORTS)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.0)
    focus()
    for it in ui.controls(studio()):
        if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("shorts"):
            ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
            time.sleep(1.2)
            break


def cancel() -> None:
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "cancel" and it.get("y", 0) > 750:
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            time.sleep(0.5)
            return


def top_scheduled():
    cells = []
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "DataItem" and n == "scheduled" and 500 < it.get("y", 0) < 1400 and it.get("x", 0) > 1200:
            cells.append(it)
    if not cells:
        return None
    return sorted(cells, key=lambda c: c["y"])[0]


def find_menu(timeout: float = 3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        for it in ui.controls(studio()):
            if "save or publish" in (it.get("name") or "").lower():
                return it
        time.sleep(0.25)
    return None


def publish_one(cell: dict) -> bool:
    focus()
    cancel()
    # Click center of Scheduled chip
    x = cell["x"] + max(cell.get("w", 80) // 2, 40)
    y = cell["y"] + max(cell.get("h", 28) // 2, 12)
    ui.click(x, y)
    menu = find_menu(2.5)
    if not menu:
        # try a second click slightly left (clock icon)
        ui.click(cell["x"] + 18, y)
        menu = find_menu(2.0)
    if not menu:
        return False
    ui.click(menu["x"] + 50, menu["y"] + 12)
    time.sleep(0.9)

    pub = None
    for it in ui.controls(studio()):
        if it.get("type") == "RadioButton" and (it.get("name") or "").lower() == "public":
            pub = it
            break
    if not pub:
        cancel()
        return False
    ui.click(pub["x"] + 14, pub["y"] + pub["h"] // 2)
    time.sleep(0.7)

    btn = None
    for prefer in ("publish", "save"):
        for it in ui.controls(studio()):
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and n == prefer and it.get("x", 0) > 1600:
                btn = it
                break
        if btn:
            break
    if not btn:
        cancel()
        return False
    ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
    time.sleep(1.6)
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "publish" and 700 < it.get("y", 0) < 1000:
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            time.sleep(1.0)
            break
    return True


def main() -> int:
    ui.setup_log(ROOT)
    goto_shorts()
    ok = fail = 0
    fails_in_row = 0
    for i in range(100):
        cell = top_scheduled()
        if not cell:
            ui.user32.SetCursorPos(900, 700)
            for _ in range(5):
                ui.user32.mouse_event(0x0800, 0, 0, -480, 0)
                time.sleep(0.1)
            time.sleep(0.5)
            cell = top_scheduled()
            if not cell:
                fails_in_row += 1
                if fails_in_row >= 3:
                    goto_shorts()
                if fails_in_row >= 6:
                    break
                continue
        fails_in_row = 0
        log(f"[{i}] click Scheduled y={cell.get('y')} x={cell.get('x')}")
        if publish_one(cell):
            ok += 1
            log(f"OK public #{ok}")
            # List often needs a refresh before next Scheduled cells reappear in UIA
            time.sleep(0.8)
            goto_shorts()
        else:
            fail += 1
            log(f"FAIL #{fail}")
            cancel()
            if fail % 3 == 0:
                goto_shorts()
            if fail > 15 and ok == 0:
                break
            if fail > 50:
                break
        time.sleep(0.5)
    log(f"COMPLETE ok={ok} fail={fail}")
    return 0 if ok > 0 and fail < ok * 2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
