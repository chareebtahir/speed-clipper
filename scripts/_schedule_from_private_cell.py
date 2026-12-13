"""Click Private visibility cells on Shorts list and Schedule at next PKT slots."""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _schedule
from _studio_helpers import dismiss_leave_site, studio
from post_next import _close_popups

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_URL = (
    "https://studio.youtube.com/channel/"
    + ui.CHANNEL_ID
    + '/videos/short?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22PRIVATE%22%5D%7D%5D'
)


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def goto_private() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    ui.user32.ShowWindow(hwnd, 3)
    time.sleep(0.25)
    ui.set_clipboard(PRIVATE_URL)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(PRIVATE_URL)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.4)
    return studio()


def cancel_if_open() -> None:
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n in {"cancel", "close"} and 200 < it.get("y", 0) < 1000:
            ui.click(it["x"] + 20, it["y"] + 10)
            time.sleep(0.4)
            break
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.25)
    dismiss_leave_site()


def private_cells() -> list[dict]:
    cells = []
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        y = it.get("y", 0)
        x = it.get("x", 0)
        if it.get("type") == "DataItem" and n == "private" and 450 < y < 1600 and x > 1000:
            cells.append(it)
    return sorted(cells, key=lambda it: it.get("y", 0))


def title_near(y: int) -> str:
    for it in ui.controls(studio()):
        n = it.get("name") or ""
        if it.get("type") == "DataItem" and n.lower().startswith("select ") and abs(it.get("y", 0) - y) < 50:
            return n[7:70]
    return f"y{y}"


def open_visibility_dialog(cell: dict) -> bool:
    cancel_if_open()
    ui.focus(studio())
    ui.click(cell["x"] + 45, cell["y"] + 16)
    time.sleep(1.2)
    menu = None
    for _ in range(8):
        for it in ui.controls(studio()):
            n = (it.get("name") or "").lower()
            if "save or publish" in n:
                menu = it
                break
        if menu:
            break
        ui.click(cell["x"] + 45, cell["y"] + 16)
        time.sleep(0.7)
    if not menu:
        # Maybe dialog already open with radios
        radios = {
            (it.get("name") or "").strip().lower()
            for it in ui.controls(studio())
            if it.get("type") == "RadioButton"
        }
        if radios & {"public", "private", "unlisted", "schedule"}:
            return True
        log("no Save or publish menu")
        return False
    ui.click(menu["x"] + 55, menu["y"] + max(menu.get("h", 18) // 2, 8))
    time.sleep(1.0)
    return True


def schedule_dialog(when: datetime) -> None:
    hwnd = studio()
    # Use existing schedule helper once radios are available
    _schedule(hwnd, when)


def mark(when: datetime, title: str) -> None:
    state = s.load_state()
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": title, "when": stamp + " PKT", "clip_id": "private-cell"}
    s.save_state(state)


def main() -> int:
    ui.setup_log(ROOT)
    ok = fail = 0
    empty = 0

    while empty < 3 and ok + fail < 20:
        hwnd = goto_private()
        _close_popups(hwnd)
        cells = private_cells()
        log(f"private_cells={len(cells)}")
        if not cells:
            empty += 1
            time.sleep(0.8)
            continue
        empty = 0
        cell = cells[0]
        title = title_near(cell.get("y", 0))
        when = s.next_slots(1, s.load_state().get("used_slots") or [])[0]
        log(f"SCHEDULE {title} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        try:
            if not open_visibility_dialog(cell):
                raise TimeoutError("visibility dialog missing")
            schedule_dialog(when)
            _close_popups(studio())
            mark(when, title)
            ok += 1
            log(f"OK {title}")
        except Exception as exc:
            fail += 1
            log(f"FAIL {title}: {exc}")
            cancel_if_open()
            if fail >= 5:
                break
        time.sleep(0.8)

    log(f"COMPLETE ok={ok} fail={fail}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
