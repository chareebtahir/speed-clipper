"""Finish any open upload Details dialog, then batch-upload remaining Shorts."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _batch_remaining import dismiss_strays, log, mark_fail, mark_ok, open_picker, upload_one
from _finish_drafts import _schedule, _type_fields, _wait_title
from post_next import _close_popups

ROOT = Path(__file__).resolve().parents[1]


def wait_details_or_idle(timeout: float = 180) -> bool:
    """Return True if Details title box is ready."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        hwnd = s.studio_hwnd()
        if not hwnd:
            time.sleep(1)
            continue
        ui.focus(hwnd)
        items = ui.controls(hwnd)
        title = ui.find_control(items, "add a title", type_name="Edit")
        if title and 150 < title.get("y", 0) < 920:
            log("Details form ready")
            return True
        blob = " ".join((it.get("name") or "").lower() for it in items)
        if "uploading" in blob and "%" in blob:
            log("Still uploading...")
            time.sleep(3)
            continue
        # Save and close / Next visible without title → scroll up
        if ui.find_control(items, "next", type_name="Button") or ui.find_control(
            items, "save and close", type_name="Button"
        ):
            log("Publish UI without title — waiting/scrolling")
            time.sleep(2)
            continue
        time.sleep(1.5)
    return False


def finish_open() -> bool:
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    skipped = set(state.get("skipped") or [])
    clips = [
        c
        for c in s.unique_approved()
        if c["clip_id"] not in done and c["clip_id"] not in skipped
    ]
    # Prefer clips that failed earlier this session
    prefer = [c for c in clips if c["clip_id"] in (state.get("failures") or {})] or clips
    if not prefer:
        return False
    if not wait_details_or_idle():
        # try clicking into details if tray has edit
        hwnd = s.studio_hwnd()
        items = ui.controls(hwnd)
        for item in items:
            n = (item.get("name") or "").lower()
            if item.get("type") == "Button" and "edit" in n and 400 < item.get("y", 0) < 900:
                ui.click(item["x"] + 30, item["y"] + item["h"] // 2)
                time.sleep(2)
                break
        if not wait_details_or_idle(60):
            return False

    clip = prefer[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    hwnd = s.studio_hwnd()
    log(f"FINISH OPEN {clip['clip_id']} | {clip['title'][:55]} | {when.strftime('%Y-%m-%d %H:%M')}")
    try:
        _type_fields(hwnd, clip)
        for _ in range(5):
            items = ui.controls(hwnd)
            names = " ".join((it.get("name") or "").lower() for it in items)
            if "click to expand" in names or (
                "schedule" in names and any(x in names for x in ("public", "private", "unlisted"))
            ):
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
        log(f"OK finished {clip['title'][:50]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        return True
    except Exception as exc:
        log(f"FAIL finish open: {exc}")
        mark_fail(clip["clip_id"], str(exc))
        return False


def batch_rest() -> int:
    state = s.load_state()
    # keep skipped from hard fails this run but clear soft ones at start of rest
    ok = fail = 0
    while True:
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        skipped = set(state.get("skipped") or [])
        clips = [
            c
            for c in s.unique_approved()
            if c["clip_id"] not in done and c["clip_id"] not in skipped
        ]
        if not clips:
            log(f"COMPLETE scheduled={len(done)} ok={ok} fail={fail}")
            return 0 if fail == 0 else 1
        clip = clips[0]
        when = s.next_slots(1, state.get("used_slots") or [])[0]
        log(
            f"UPLOAD {len(done)+1}/{len(done)+len(clips)} {clip['clip_id']} | "
            f"{clip['title'][:55]} | {when.strftime('%Y-%m-%d %H:%M')}"
        )
        try:
            # If a details form is already up, finish it as this clip
            hwnd = s.studio_hwnd()
            title = ui.find_control(ui.controls(hwnd), "add a title", type_name="Edit")
            if title and 150 < title.get("y", 0) < 920:
                log("Reusing open details form")
                _type_fields(hwnd, clip)
                for _ in range(5):
                    items = ui.controls(hwnd)
                    names = " ".join((it.get("name") or "").lower() for it in items)
                    if "click to expand" in names:
                        break
                    nxt = ui.find_control(items, "next", type_name="Button")
                    if nxt and 500 < nxt.get("y", 0) < 920:
                        s._click_item(nxt)
                        time.sleep(1.2)
                    else:
                        break
                _schedule(hwnd, when)
                _close_popups(hwnd)
            else:
                upload_one(clip, when)
            mark_ok(clip, when)
            ok += 1
            log(f"OK {clip['title'][:50]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        except Exception as exc:
            fail += 1
            mark_fail(clip["clip_id"], str(exc))
            log(f"FAIL {clip['clip_id']}: {exc}")
            dismiss_strays()
            try:
                _close_popups(s.studio_hwnd())
            except Exception:
                pass
            # If select files failed because dialog was open, try finish_open once
            if "select files" in str(exc).lower() or "title box" in str(exc).lower():
                if finish_open():
                    ok += 1
                    fail -= 1
            time.sleep(2)
        time.sleep(1.2)


def main() -> int:
    ui.setup_log(ROOT)
    # Clear skips from previous broken run so we retry everything not scheduled
    state = s.load_state()
    state["skipped"] = []
    s.save_state(state)
    dismiss_strays()
    finish_open()
    return batch_rest()


if __name__ == "__main__":
    raise SystemExit(main())
