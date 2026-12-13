"""Use the already-open Open dialog + finish title/schedule for next clip."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _batch_remaining import log, mark_fail, mark_ok
from _finish_drafts import _schedule, _type_fields, _wait_title
from post_next import _close_popups
from _upload_one_now import studio

ROOT = Path(__file__).resolve().parents[1]


def dismiss_leave_site() -> None:
    for hwnd, title, _cls in ui._windows():
        if "leave site" in (title or "").lower():
            ui.focus(hwnd)
            time.sleep(0.3)
            # Prefer Cancel / Stay on page
            items = []
            try:
                items = ui.controls(hwnd)
            except Exception:
                pass
            for needle in ("cancel", "stay", "leave"):
                btn = ui.find_control(items, needle, type_name="Button")
                if btn and needle != "leave":
                    ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
                    time.sleep(0.5)
                    return
            # default: Escape = cancel
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.4)


def main() -> int:
    ui.setup_log(ROOT)
    dismiss_leave_site()
    state = s.load_state()
    state["skipped"] = []
    s.save_state(state)
    done = set(state.get("scheduled") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    clip = clips[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"COMPLETE_OPEN {clip['clip_id']} | {clip['title'][:55]} | {when}")

    dialog = ui.file_dialog()
    if not dialog:
        # try invoke again
        hwnd = studio()
        ui.focus(hwnd)
        ui.invoke_button(hwnd, "Select files")
        for _ in range(30):
            dismiss_leave_site()
            dialog = ui.file_dialog()
            if dialog:
                break
            time.sleep(0.4)
    if not dialog:
        log("No Open dialog")
        return 1

    try:
        ui.choose_file(Path(clip["video"]), timeout=20)
        time.sleep(3)
        hwnd = studio()
        ui.focus(hwnd)
        _wait_title(hwnd)
        _type_fields(hwnd, clip)
        for _ in range(5):
            hwnd = studio()
            items = ui.controls(hwnd)
            names = " ".join((it.get("name") or "").lower() for it in items)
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
            time.sleep(1.2)
        _schedule(hwnd, when)
        _close_popups(hwnd)
        mark_ok(clip, when)
        log(f"OK {when.strftime('%Y-%m-%d %H:%M')} PKT")
        return 0
    except Exception as exc:
        mark_fail(clip["clip_id"], str(exc))
        log(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
