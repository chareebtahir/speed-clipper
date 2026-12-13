"""Careful single upload with step logging."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _batch_remaining import log, mark_ok, mark_fail, dismiss_strays
from _finish_drafts import _schedule, _type_fields, _wait_title
from post_next import _close_popups
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ui.setup_log(ROOT)
    dismiss_strays()
    dismiss_leave_site()
    state = s.load_state()
    state["skipped"] = []
    s.save_state(state)
    done = set(state.get("scheduled") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    clip = clips[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"CAREFUL {clip['clip_id']} | {clip['title'][:50]} | {when}")

    hwnd = studio()
    ui.focus(hwnd)
    url = ui.UPLOAD_URL
    ui.set_clipboard(url)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.3)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(url)
    ui._tap(ui.VK_RETURN)
    log("navigated to upload URL")

    btn = None
    title = None
    for i in range(40):
        dismiss_leave_site()
        hwnd = studio()
        ui.focus(hwnd)
        try:
            items = ui.controls(hwnd)
        except Exception as exc:
            log(f"controls err {exc}")
            time.sleep(1)
            continue
        btn = ui.find_control(items, "select files", type_name="Button")
        title = ui.find_control(items, "add a title", type_name="Edit")
        log(f"wait {i}: select={bool(btn)} title={bool(title)}")
        if title and 150 < title.get("y", 0) < 900:
            log("details already open — finishing")
            break
        if btn:
            break
        time.sleep(0.8)

    if title and 150 < title.get("y", 0) < 900:
        pass
    else:
        if not btn:
            log("FAIL no select files")
            return 1
        log(f"clicking select files at {btn['x']+btn['w']//2},{btn['y']+btn['h']//2}")
        ui.focus(hwnd)
        time.sleep(0.3)
        # mouse click
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
        dialog = None
        for i in range(40):
            dismiss_leave_site()
            dialog = ui.file_dialog()
            log(f"dialog wait {i}: {dialog}")
            if dialog:
                break
            # try invoke once
            if i == 5:
                ui.invoke_button(studio(), "Select files")
            if i == 15:
                ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
            time.sleep(0.4)
        if not dialog:
            log("FAIL no open dialog")
            for h, t, c in ui._windows():
                if c == "#32770" or "Open" in t or "Leave" in t:
                    log(f"win {h} {c} {t[:60]}")
            return 1
        log(f"choosing file {clip['video']}")
        ui.choose_file(Path(clip["video"]), timeout=25)
        time.sleep(3)

    try:
        hwnd = studio()
        ui.focus(hwnd)
        _wait_title(hwnd)
        log("title ready — filling")
        _type_fields(hwnd, clip)
        log("fields filled — advancing")
        for step in range(6):
            hwnd = studio()
            items = ui.controls(hwnd)
            names = " ".join((it.get("name") or "").lower() for it in items)
            log(f"advance {step}: expand={'click to expand' in names} schedule={'schedule' in names}")
            if "click to expand" in names:
                break
            nxt = None
            for item in items:
                if (
                    item.get("type") == "Button"
                    and (item.get("name") or "").strip().lower() == "next"
                    and 500 < item.get("y", 0) < 920
                ):
                    nxt = item
                    break
            if not nxt:
                break
            s._click_item(nxt)
            time.sleep(1.3)
        log("scheduling")
        _schedule(studio(), when)
        _close_popups(studio())
        mark_ok(clip, when)
        log(f"OK {when.strftime('%Y-%m-%d %H:%M')} PKT")
        return 0
    except Exception as exc:
        mark_fail(clip["clip_id"], str(exc))
        log(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
