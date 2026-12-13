"""Schedule the Draft copy of 'Speed: It's what he hugs'."""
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


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def filter_hugs() -> int:
    url = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"
    hwnd = studio()
    ui.focus(hwnd)
    ui.user32.ShowWindow(hwnd, 3)
    time.sleep(0.25)
    ui.set_clipboard(url)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(url)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.2)
    hwnd = studio()
    for it in ui.controls(hwnd):
        if it.get("type") == "Edit" and "filter" in (it.get("name") or "").lower():
            ui.fill_control(hwnd, it, "hugs")
            time.sleep(2.0)
            break
    else:
        for it in ui.controls(hwnd):
            if it.get("type") == "Edit" and 300 < it.get("y", 0) < 560:
                ui.click(it["x"] + 40, it["y"] + 12)
                time.sleep(0.2)
                ui.hotkey(ui.VK_CONTROL, ui.VK_A)
                ui.paste_text("hugs")
                ui._tap(ui.VK_RETURN)
                time.sleep(2.0)
                break
    return studio()


def find_draft_row():
    items = ui.controls(studio())
    draft_ys = [
        it.get("y", 0)
        for it in items
        if it.get("type") == "DataItem" and (it.get("name") or "").strip().lower() == "draft"
    ]
    for y in draft_ys:
        for it in items:
            n = it.get("name") or ""
            if it.get("type") == "DataItem" and n.lower().startswith("select ") and abs(it.get("y", 0) - y) < 40:
                return {"title": n[7:], "y": y, "select": it}
    return None


def open_edit_draft(row) -> None:
    y = row["y"]
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "edit draft" and abs(it.get("y", 0) - y) < 80:
            ui.click(it["x"] + 30, it["y"] + 12)
            time.sleep(2.2)
            return
    # pencil hover
    ui.user32.SetCursorPos(int(row["select"]["x"] + 180), int(y + 16))
    time.sleep(0.4)
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if "edit draft" in n:
            ui.click(it["x"] + 20, it["y"] + 10)
            time.sleep(2.2)
            return
    ui.click(row["select"]["x"] + 160, y + 16)
    time.sleep(0.3)
    ui.click(row["select"]["x"] + 160, y + 16)
    time.sleep(2.2)


def to_visibility() -> int:
    for _ in range(12):
        hwnd = studio()
        radios = {
            (it.get("name") or "").strip().lower()
            for it in ui.controls(hwnd)
            if it.get("type") == "RadioButton"
        }
        if radios & {"public", "private", "unlisted", "schedule"}:
            return hwnd
        for it in ui.controls(hwnd):
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "TabItem" and n == "visibility":
                ui.click(it["x"] + 20, it["y"] + 12)
                time.sleep(1.2)
                return studio()
        nxt = None
        for it in ui.controls(hwnd):
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and n == "next" and it.get("x", 0) > 900:
                nxt = it
                break
        if nxt:
            ui.click(nxt["x"] + 30, nxt["y"] + 12)
            time.sleep(1.3)
            continue
        ui.user32.SetCursorPos(700, 650)
        ui.user32.mouse_event(0x0800, 0, 0, -720, 0)
        time.sleep(0.4)
    raise TimeoutError("Visibility not reached")


def main() -> int:
    ui.setup_log(ROOT)
    filter_hugs()
    _close_popups(studio())
    row = find_draft_row()
    if not row:
        log("No Draft hugs row found")
        # dump statuses
        for it in ui.controls(studio()):
            n = (it.get("name") or "")
            if it.get("type") == "DataItem" and n.lower() in {"draft", "private", "scheduled", "public"}:
                log(f"vis y={it.get('y')} {n}")
        return 1
    when = s.next_slots(1, s.load_state().get("used_slots") or [])[0]
    log(f"OPEN draft {row['title'][:60]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
    open_edit_draft(row)
    hwnd = to_visibility()
    try:
        _schedule(hwnd, when)
    except Exception as exc:
        log(f"schedule warn: {exc}")
        # fallback Save path
        texts = [
            it
            for it in ui.controls(studio())
            if (it.get("name") or "").strip().lower() == "schedule" and it.get("type") == "Text"
        ]
        if texts:
            opt = max(texts, key=lambda it: it.get("y", 0))
            ui.click(opt["x"] + 24, opt["y"] + 10)
            time.sleep(1.0)
        for it in ui.controls(studio()):
            if it.get("type") == "Button" and (it.get("name") or "").lower() == "click to expand":
                ui.click(it["x"] + 10, it["y"] + 10)
                time.sleep(0.8)
                break
        s._set_when(studio(), when)
        for it in ui.controls(studio()):
            n = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and n in {"schedule", "save", "publish"} and it.get("x", 0) > 1400:
                ui.click(it["x"] + it.get("w", 40) // 2, it["y"] + 10)
                time.sleep(1.5)
                break
    state = s.load_state()
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": row["title"], "when": stamp + " PKT", "clip_id": "hugs-draft"}
    s.save_state(state)
    log(f"OK {stamp} PKT")
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.5)
    dismiss_leave_site()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
