"""Schedule all Private Speed Shorts at next 1-4 PM PKT slots."""
from __future__ import annotations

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
    time.sleep(0.3)
    ui.set_clipboard(PRIVATE_URL)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(PRIVATE_URL)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.5)
    hwnd = studio()
    for it in ui.controls(hwnd):
        if it.get("type") == "TabItem" and (it.get("name") or "").strip().lower() == "shorts":
            ui.click(it["x"] + 30, it["y"] + 15)
            time.sleep(1.2)
            break
    return studio()


def private_rows() -> list[dict]:
    rows = []
    items = ui.controls(studio())
    for it in items:
        n = it.get("name") or ""
        if it.get("type") != "DataItem" or not n.lower().startswith("select "):
            continue
        title = n[7:].strip()
        low = title.lower()
        if low in {"all", "visibility", "draft", "private", "public", "scheduled"}:
            continue
        if "speed" not in low and "clip " not in low and "#shorts" not in low:
            continue
        rows.append({"title": title, "y": it.get("y", 0), "select": it})
    return rows


def open_details(row: dict) -> None:
    y = row["y"]
    hwnd = studio()
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n in {"edit draft", "edit", "details"} and abs(it.get("y", 0) - y) < 90:
            ui.click(it["x"] + 24, it["y"] + max(it.get("h", 20) // 2, 8))
            time.sleep(2.2)
            return
    # hover + pencil
    ui.user32.SetCursorPos(int(row["select"]["x"] + 160), int(y + 18))
    time.sleep(0.4)
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if "edit" in n and it.get("type") == "Button" and abs(it.get("y", 0) - y) < 100:
            ui.click(it["x"] + 20, it["y"] + 10)
            time.sleep(2.2)
            return
    ui.click(row["select"]["x"] + 160, y + 18)
    time.sleep(0.3)
    ui.click(row["select"]["x"] + 160, y + 18)
    time.sleep(2.2)


def go_visibility(hwnd: int) -> int:
    for _ in range(12):
        hwnd = studio()
        items = ui.controls(hwnd)
        radios = {
            (it.get("name") or "").strip().lower()
            for it in items
            if it.get("type") == "RadioButton"
        }
        if radios & {"public", "private", "unlisted", "schedule"}:
            return hwnd
        for it in items:
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "TabItem" and n == "visibility":
                ui.click(it["x"] + 20, it["y"] + 12)
                time.sleep(1.3)
                return studio()
        nxt = None
        for it in items:
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and n == "next" and it.get("x", 0) > 850:
                nxt = it
                break
        if nxt:
            ui.click(nxt["x"] + 30, nxt["y"] + 12)
            time.sleep(1.4)
            continue
        # scroll details page toward visibility
        ui.user32.SetCursorPos(700, 650)
        ui.user32.mouse_event(0x0800, 0, 0, -720, 0)
        time.sleep(0.45)
    raise TimeoutError("Visibility not found")


def mark(when, title: str) -> None:
    state = s.load_state()
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": title, "when": stamp + " PKT", "clip_id": "private-studio"}
    s.save_state(state)


def main() -> int:
    ui.setup_log(ROOT)
    ok = fail = 0
    seen: set[str] = set()

    for round_i in range(30):
        hwnd = goto_private()
        _close_popups(hwnd)
        rows = [r for r in private_rows() if r["title"] not in seen]
        log(f"round={round_i} private={len(rows)}")
        if not rows:
            log(f"COMPLETE ok={ok} fail={fail}")
            return 0 if fail == 0 else 1

        row = rows[0]
        seen.add(row["title"])
        when = s.next_slots(1, s.load_state().get("used_slots") or [])[0]
        log(f"OPEN {row['title'][:70]}")
        log(f"SLOT {when.strftime('%Y-%m-%d %H:%M')} PKT")
        try:
            open_details(row)
            hwnd = go_visibility(studio())
            _schedule(hwnd, when)
            _close_popups(studio())
            mark(when, row["title"])
            ok += 1
            log(f"OK {row['title'][:55]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        except Exception as exc:
            fail += 1
            log(f"FAIL {row['title'][:55]}: {exc}")
            try:
                ui.focus(studio())
                ui._tap(ui.VK_ESCAPE)
                time.sleep(0.4)
                dismiss_leave_site()
            except Exception:
                pass
            if fail >= 6:
                log(f"STOP ok={ok} fail={fail}")
                return 1
        time.sleep(0.8)

    log(f"COMPLETE ok={ok} fail={fail}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
