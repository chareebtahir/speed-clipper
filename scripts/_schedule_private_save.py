"""Private Shorts list -> visibility dialog -> Schedule -> Save (not Schedule button)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _studio_helpers import dismiss_leave_site, studio as studio_strict
from post_next import _close_popups

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_URL = (
    "https://studio.youtube.com/channel/"
    + ui.CHANNEL_ID
    + '/videos/short?filter=%5B%7B%22name%22%3A%22VISIBILITY%22%2C%22value%22%3A%5B%22PRIVATE%22%5D%7D%5D'
)


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def studio() -> int:
    # Prefer Channel content / Studio; also accept hwnd we just navigated
    try:
        return studio_strict()
    except Exception:
        for h, t, _c in ui._windows():
            low = (t or "").lower()
            if "google chrome" in low and "0.0.0.4" not in low and (
                "channel content" in low or "youtube studio" in low or "video details" in low
            ):
                return h
        raise


def goto_private() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    ui.user32.ShowWindow(hwnd, 3)
    time.sleep(0.3)
    ui.set_clipboard(PRIVATE_URL)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(PRIVATE_URL)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.5)
    return studio()


def private_cells():
    cells = []
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "DataItem" and n == "private" and it.get("x", 0) > 1000 and 500 < it.get("y", 0) < 1200:
            cells.append(it)
    return sorted(cells, key=lambda it: it.get("y", 0))


def title_near(y: int) -> str:
    for it in ui.controls(studio()):
        n = it.get("name") or ""
        if it.get("type") == "DataItem" and n.lower().startswith("select ") and abs(it.get("y", 0) - y) < 55:
            return n[7:70]
    return f"y{y}"


def open_dialog(cell) -> None:
    ui.focus(studio())
    ui.click(cell["x"] + 40, cell["y"] + 14)
    time.sleep(1.0)
    # dismiss share-private if it opened
    for it in ui.controls(studio()):
        n = (it.get("name") or "").lower()
        if "share video privately" in n:
            for b in ui.controls(studio()):
                if b.get("type") == "Button" and (b.get("name") or "").strip().lower() == "cancel" and b.get("y", 0) > 700:
                    ui.click(b["x"] + b.get("w", 40) // 2, b["y"] + 10)
                    time.sleep(0.6)
                    break
            # reopen visibility
            ui.click(cell["x"] + 40, cell["y"] + 14)
            time.sleep(1.0)
            break
    for it in ui.controls(studio()):
        n = (it.get("name") or "").lower()
        if "save or publish" in n:
            ui.click(it["x"] + 55, it["y"] + max(it.get("h", 16) // 2, 8))
            time.sleep(1.0)
            return
    # already expanded?
    radios = {(it.get("name") or "").strip().lower() for it in ui.controls(studio()) if it.get("type") == "RadioButton"}
    if radios & {"public", "private", "unlisted"}:
        return
    raise TimeoutError("visibility dialog not open")


def pick_schedule_option() -> None:
    # Prefer Schedule Text (visibility option), not bottom button
    texts = [
        it
        for it in ui.controls(studio())
        if (it.get("name") or "").strip().lower() == "schedule"
        and it.get("type") == "Text"
        and 500 < it.get("y", 0) < 900
    ]
    if texts:
        opt = max(texts, key=lambda it: it.get("y", 0))
        ui.click(opt["x"] + 24, opt["y"] + 10)
        time.sleep(1.1)
        return
    for it in ui.controls(studio()):
        if it.get("type") == "RadioButton" and (it.get("name") or "").strip().lower() == "schedule":
            ui.click(it["x"] + 14, it["y"] + 10)
            time.sleep(1.1)
            return
    raise TimeoutError("Schedule option missing")


def expand_and_set(when) -> None:
    hwnd = studio()
    # Click to expand if present
    for _ in range(6):
        expand = None
        for it in ui.controls(hwnd):
            n = (it.get("name") or "").lower()
            if it.get("type") == "Button" and n == "click to expand" and 500 < it.get("y", 0) < 950:
                expand = it
                break
        if expand:
            ui.click(expand["x"] + expand.get("w", 20) // 2, expand["y"] + 10)
            time.sleep(1.0)
        try:
            s._set_when(hwnd, when)
            return
        except Exception as exc:
            log(f"set_when retry: {exc}")
            time.sleep(0.5)
    raise TimeoutError("Could not set schedule datetime")


def click_save() -> None:
    # Bottom-right Save in visibility dialog
    saves = [
        it
        for it in ui.controls(studio())
        if it.get("type") == "Button"
        and (it.get("name") or "").strip().lower() == "save"
        and it.get("x", 0) > 1500
        and 700 < it.get("y", 0) < 1000
    ]
    if not saves:
        saves = [
            it
            for it in ui.controls(studio())
            if it.get("type") == "Button" and (it.get("name") or "").strip().lower() in {"save", "schedule", "publish"}
            and it.get("x", 0) > 1400
        ]
    if not saves:
        raise TimeoutError("Save button missing")
    btn = max(saves, key=lambda it: (it.get("x", 0), it.get("y", 0)))
    ui.click(btn["x"] + btn.get("w", 40) // 2, btn["y"] + btn.get("h", 20) // 2)
    time.sleep(1.8)
    # soft confirm
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n in {"got it", "done", "ok", "publish", "save"} and 600 < it.get("y", 0) < 1000:
            if n == "got it":
                ui.click(it["x"] + 20, it["y"] + 10)
                time.sleep(0.6)
                break


def mark(when, title: str) -> None:
    state = s.load_state()
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": title, "when": stamp + " PKT", "clip_id": "private-save"}
    s.save_state(state)


def main() -> int:
    ui.setup_log(ROOT)
    ok = fail = 0
    for round_i in range(10):
        hwnd = goto_private()
        _close_popups(hwnd)
        cells = private_cells()
        log(f"round={round_i} private_cells={len(cells)}")
        if not cells:
            log(f"COMPLETE ok={ok} fail={fail}")
            return 0 if fail == 0 else 1
        cell = cells[0]
        title = title_near(cell.get("y", 0))
        when = s.next_slots(1, s.load_state().get("used_slots") or [])[0]
        log(f"SCHEDULE {title} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        try:
            open_dialog(cell)
            pick_schedule_option()
            expand_and_set(when)
            click_save()
            mark(when, title)
            ok += 1
            log(f"OK {title}")
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.5)
            dismiss_leave_site()
        except Exception as exc:
            fail += 1
            log(f"FAIL {title}: {exc}")
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.4)
            dismiss_leave_site()
            if fail >= 4:
                break
        time.sleep(0.8)
    log(f"COMPLETE ok={ok} fail={fail}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
