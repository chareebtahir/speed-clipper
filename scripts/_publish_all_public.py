"""Set every Scheduled Speed Short to Public via content-list visibility dialog."""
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
CONTENT = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/upload"
user32 = ctypes.windll.user32


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def focus() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    user32.ShowWindow(hwnd, 3)
    time.sleep(0.25)
    return studio()


def goto(url: str) -> int:
    hwnd = focus()
    ui.set_clipboard(url)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(url)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.0)
    return focus()


def shorts_tab() -> None:
    for it in ui.controls(studio()):
        if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("shorts"):
            ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
            time.sleep(1.2)
            return


def cancel_if_open() -> None:
    for it in ui.controls(studio()):
        name = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and name == "cancel" and 780 < it.get("y", 0) < 980:
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            time.sleep(0.6)
            return


def scheduled_cells():
    cells = []
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        y = it.get("y", 0)
        x = it.get("x", 0)
        # Visibility column value only (exact "Scheduled", not date column)
        if it.get("type") == "DataItem" and n == "scheduled" and 480 < y < 1600 and x > 1100:
            cells.append(it)
    return sorted(cells, key=lambda it: it.get("y", 0))


def title_near(y: int) -> str:
    for it in ui.controls(studio()):
        n = it.get("name") or ""
        if it.get("type") == "DataItem" and n.lower().startswith("select ") and abs(it.get("y", 0) - y) < 45:
            return n[7:70]
    return f"y{y}"


def publish_cell(cell: dict) -> bool:
    cancel_if_open()
    ui.focus(studio())
    ui.click(cell["x"] + 45, cell["y"] + 16)
    time.sleep(1.2)

    # Save or publish dropdown
    menu = None
    for _ in range(8):
        for it in ui.controls(studio()):
            n = (it.get("name") or "").lower()
            if "save or publish" in n:
                menu = it
                break
        if menu:
            break
        # retry click
        ui.click(cell["x"] + 45, cell["y"] + 16)
        time.sleep(0.8)
    if not menu:
        log("no Save or publish")
        cancel_if_open()
        return False
    ui.click(menu["x"] + 55, menu["y"] + max(menu.get("h", 18) // 2, 8))
    time.sleep(1.0)

    pub = None
    for it in ui.controls(studio()):
        if it.get("type") == "RadioButton" and (it.get("name") or "").lower() == "public":
            pub = it
            break
    if not pub:
        log("no Public radio")
        cancel_if_open()
        return False
    ui.click(pub["x"] + 14, pub["y"] + max(pub.get("h", 16) // 2, 8))
    time.sleep(0.8)

    btn = None
    for prefer in ("publish", "save"):
        for it in ui.controls(studio()):
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and n == prefer and it.get("x", 0) > 1600 and 780 < it.get("y", 0) < 980:
                btn = it
                break
        if btn:
            break
    if not btn:
        log("no Publish button")
        cancel_if_open()
        return False
    ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
    time.sleep(1.8)
    # confirm dialog
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "publish" and 700 < it.get("y", 0) < 1000:
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            time.sleep(1.2)
            break
    return True


def delete_abandoned() -> int:
    goto(CONTENT)
    for it in ui.controls(studio()):
        if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("videos"):
            ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
            time.sleep(1.2)
            break
    deleted = 0
    for _ in range(8):
        btn = None
        for it in ui.controls(studio()):
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and n == "delete video" and 450 < it.get("y", 0) < 950:
                btn = it
                break
        if not btn:
            break
        log(f"DELETE y={btn.get('y')}")
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
        time.sleep(1.0)
        for it in ui.controls(studio()):
            if it.get("type") == "CheckBox" and 300 < it.get("y", 0) < 900:
                ui.click(it["x"] + 8, it["y"] + 8)
                time.sleep(0.15)
        for it in ui.controls(studio()):
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and n in {"delete", "delete forever"}:
                ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
                time.sleep(1.5)
                deleted += 1
                break
        else:
            cancel_if_open()
            break
    return deleted


def main() -> int:
    ui.setup_log(ROOT)
    deleted = delete_abandoned()
    log(f"deleted_abandoned={deleted}")

    goto(SHORTS)
    shorts_tab()
    ok = fail = 0
    empty_rounds = 0

    while empty_rounds < 4:
        cancel_if_open()
        cells = scheduled_cells()
        log(f"scheduled_cells={len(cells)}")
        if not cells:
            empty_rounds += 1
            # scroll for more
            ui.user32.SetCursorPos(900, 700)
            for _ in range(6):
                ui.user32.mouse_event(0x0800, 0, 0, -480, 0)
                time.sleep(0.12)
            time.sleep(0.6)
            if empty_rounds >= 2:
                goto(SHORTS)
                shorts_tab()
            continue

        empty_rounds = 0
        cell = cells[0]
        title = title_near(cell.get("y", 0))
        log(f"PUBLIC {title}")
        try:
            if publish_cell(cell):
                ok += 1
                log(f"OK {title}")
            else:
                fail += 1
                log(f"FAIL {title}")
                goto(SHORTS)
                shorts_tab()
        except Exception as exc:
            fail += 1
            log(f"FAIL {title}: {exc}")
            cancel_if_open()
            goto(SHORTS)
            shorts_tab()
        time.sleep(0.7)

    log(f"COMPLETE ok={ok} fail={fail} deleted_abandoned={deleted}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
