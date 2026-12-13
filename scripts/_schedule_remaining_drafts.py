"""Schedule every Draft/Private Speed Short still in Studio at 1-4 PM PKT.

Works from Studio list (does not need local approved files).
"""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _schedule
from _studio_helpers import dismiss_leave_site, studio
from post_next import _close_popups

ROOT = Path(__file__).resolve().parents[1]
SHORTS = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"
user32 = ctypes.windll.user32


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def focus() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    user32.ShowWindow(hwnd, 3)
    time.sleep(0.3)
    return studio()


def goto_shorts() -> int:
    hwnd = focus()
    ui.set_clipboard(SHORTS)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(SHORTS)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.2)
    hwnd = focus()
    for it in ui.controls(hwnd):
        if it.get("type") == "TabItem" and (it.get("name") or "").strip().lower() == "shorts":
            ui.click(it["x"] + 30, it["y"] + 15)
            time.sleep(1.4)
            break
    return focus()


def click_save_if_present() -> bool:
    hwnd = focus()
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "save" and it.get("x", 0) > 700:
            ui.click(it["x"] + it.get("w", 40) // 2, it["y"] + it.get("h", 20) // 2)
            time.sleep(1.5)
            log("saved current details")
            return True
    return False


def open_visibility_filter() -> bool:
    """Open Visibility filter dropdown on content list."""
    hwnd = focus()
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").strip().lower()
        t = it.get("type")
        if t in {"Button", "ComboBox", "MenuItem", "Text"} and "visibility" in n and 300 < it.get("y", 0) < 560:
            ui.click(it["x"] + 20, it["y"] + 12)
            time.sleep(0.8)
            return True
    # Fallback: look for Filter chip row
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").strip().lower()
        if "visibility" in n and it.get("y", 0) < 600:
            ui.click(it["x"] + 10, it["y"] + 10)
            time.sleep(0.8)
            return True
    return False


def pick_filter_option(*labels: str) -> bool:
    hwnd = focus()
    wanted = {x.lower() for x in labels}
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") in {"MenuItem", "ListItem", "CheckBox", "RadioButton", "Text", "Button"} and n in wanted:
            ui.click(it["x"] + 20, it["y"] + 10)
            time.sleep(1.2)
            return True
        # partial: "Draft (3)" etc
        for lab in wanted:
            if n.startswith(lab + " ") or n.startswith(lab + "(") or n == lab:
                ui.click(it["x"] + 20, it["y"] + 10)
                time.sleep(1.2)
                return True
    return False


def draft_like_rows() -> list[dict]:
    rows = []
    hwnd = studio()
    items = ui.controls(hwnd)
    for it in items:
        n = it.get("name") or ""
        if it.get("type") != "DataItem" or not n.lower().startswith("select "):
            continue
        title = n[7:]
        low = title.lower()
        if "speed" not in low and "clip " not in low and "#shorts" not in low:
            continue
        y = it.get("y", 0)
        nearby = " ".join(
            (x.get("name") or "").lower()
            for x in items
            if abs(x.get("y", 0) - y) < 55
        )
        if any(k in nearby for k in ("draft", "private", "unlisted")) or "scheduled" not in nearby:
            # Prefer true drafts/private; skip already public if nearby says public only
            if "public" in nearby and "draft" not in nearby and "private" not in nearby and "scheduled" not in nearby:
                continue
        if "public" in nearby and "draft" not in nearby and "private" not in nearby:
            continue
        rows.append({"title": title, "y": y, "select": it, "nearby": nearby})
    return rows


def click_edit_draft(row: dict) -> bool:
    hwnd = studio()
    y = row["y"]
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n in {"edit draft", "edit", "details"} and abs(it.get("y", 0) - y) < 80:
            ui.click(it["x"] + 24, it["y"] + max(it.get("h", 20) // 2, 8))
            time.sleep(2.0)
            return True
    # hover pencil approx then details
    ui.user32.SetCursorPos(980, int(y + 20))
    time.sleep(0.35)
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if "edit draft" in n or n == "details":
            ui.click(it["x"] + 20, it["y"] + 10)
            time.sleep(2.0)
            return True
    ui.click(row["select"]["x"] + 140, y + 18)
    time.sleep(0.25)
    ui.click(row["select"]["x"] + 140, y + 18)
    time.sleep(2.0)
    return True


def on_details_or_upload() -> bool:
    hwnd = studio()
    for h, t, _c in ui._windows():
        if h != hwnd:
            continue
        low = (t or "").lower()
        if "video details" in low or "upload videos" in low or "drafts" in low:
            return True
    # visibility radios
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "RadioButton" and n in {"public", "private", "unlisted", "schedule"}:
            return True
    return False


def advance_to_visibility(hwnd: int) -> int:
    for _ in range(10):
        hwnd = studio()
        items = ui.controls(hwnd)
        radios = {
            (it.get("name") or "").strip().lower()
            for it in items
            if it.get("type") == "RadioButton" and 250 < it.get("y", 0) < 1200
        }
        if radios & {"public", "private", "unlisted", "schedule"}:
            return hwnd
        # Already on edit page: open Visibility via sidebar/tab
        for it in items:
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "TabItem" and n == "visibility":
                ui.click(it["x"] + 20, it["y"] + 10)
                time.sleep(1.2)
                return studio()
        nxt = None
        for it in items:
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and n == "next" and it.get("x", 0) > 900:
                nxt = it
                break
        if not nxt:
            # Scroll down looking for visibility on details page
            ui.user32.SetCursorPos(700, 650)
            ui.user32.mouse_event(0x0800, 0, 0, -720, 0)
            time.sleep(0.4)
            continue
        ui.click(nxt["x"] + 30, nxt["y"] + 12)
        time.sleep(1.4)
    raise TimeoutError("Visibility not reached")


def mark_slot(when, title: str) -> None:
    state = s.load_state()
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": title, "when": stamp + " PKT", "clip_id": "studio-draft"}
    s.save_state(state)


def main() -> int:
    ui.setup_log(ROOT)
    click_save_if_present()
    hwnd = goto_shorts()
    _close_popups(hwnd)

    # Prefer Visibility=Draft filter
    if open_visibility_filter():
        if not pick_filter_option("draft", "drafts", "private"):
            log("filter option Draft/Private not found — continuing unfiltered")
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.4)
    else:
        log("visibility filter control not found — scanning rows")

    ok = fail = 0
    seen: set[str] = set()

    for round_i in range(40):
        hwnd = focus()
        rows = [r for r in draft_like_rows() if r["title"] not in seen]
        log(f"round={round_i} draft_like={len(rows)}")
        if not rows:
            # try scrolling for more
            ui.user32.SetCursorPos(900, 650)
            for _ in range(4):
                ui.user32.mouse_event(0x0800, 0, 0, -360, 0)
                time.sleep(0.08)
            time.sleep(0.5)
            rows = [r for r in draft_like_rows() if r["title"] not in seen]
            if not rows:
                log(f"COMPLETE ok={ok} fail={fail}")
                return 0 if fail == 0 else 1

        row = rows[0]
        seen.add(row["title"])
        when = s.next_slots(1, s.load_state().get("used_slots") or [])[0]
        log(f"OPEN {row['title'][:70]} nearby={row['nearby'][:60]}")
        log(f"SLOT {when.strftime('%Y-%m-%d %H:%M')} PKT")
        try:
            click_edit_draft(row)
            time.sleep(1.0)
            if not on_details_or_upload():
                raise TimeoutError("details did not open")
            hwnd = advance_to_visibility(studio())
            _schedule(hwnd, when)
            _close_popups(studio())
            mark_slot(when, row["title"])
            ok += 1
            log(f"OK {row['title'][:50]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        except Exception as exc:
            fail += 1
            log(f"FAIL {row['title'][:50]}: {exc}")
            try:
                ui.focus(studio())
                ui._tap(ui.VK_ESCAPE)
                time.sleep(0.4)
                dismiss_leave_site()
            except Exception:
                pass
            if fail >= 8:
                log(f"STOP ok={ok} fail={fail}")
                return 1
        hwnd = goto_shorts()
        _close_popups(hwnd)
        if open_visibility_filter():
            pick_filter_option("draft", "drafts", "private")
        time.sleep(0.8)

    log(f"COMPLETE ok={ok} fail={fail}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
