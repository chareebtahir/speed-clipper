"""Recover: dismiss leave dialog, finish any draft/tray upload, then batch remaining."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _batch_remaining import log, mark_fail, mark_ok
from _finish_drafts import _schedule, _type_fields, _wait_title
from post_next import SHORTS_URL, _close_popups, _expand_tray
from _upload_one_now import dismiss_leave_site, go_upload, studio, upload_one

ROOT = Path(__file__).resolve().parents[1]


def click_cancel_leave() -> None:
    hwnd = studio()
    ui.focus(hwnd)
    items = ui.controls(hwnd)
    cancel = ui.find_control(items, "cancel", type_name="Button")
    if cancel and 1200 < cancel.get("x", 0) < 1500 and 300 < cancel.get("y", 0) < 450:
        ui.click(cancel["x"] + cancel["w"] // 2, cancel["y"] + cancel["h"] // 2)
        time.sleep(0.8)
        log("Clicked Cancel on leave dialog")
        return
    leave = ui.find_control(items, "leave", type_name="Button")
    # If only Leave, Escape
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.5)


def try_tray_edit(clip: dict) -> bool:
    hwnd = studio()
    ui.focus(hwnd)
    _expand_tray(hwnd)
    stem = Path(clip["video"]).stem.lower()
    items = ui.controls(hwnd)
    for item in items:
        name = (item.get("name") or "").lower()
        if item.get("type") == "Button" and "edit" in name and stem in name and 400 < item.get("y", 0) < 950:
            ui.click(item["x"] + 40, item["y"] + item["h"] // 2)
            time.sleep(2.0)
            return True
        if item.get("type") == "Button" and name.startswith("edit video") and 400 < item.get("y", 0) < 950:
            ui.click(item["x"] + 40, item["y"] + item["h"] // 2)
            time.sleep(2.0)
            return True
    return False


def try_draft_filter(clip: dict) -> bool:
    ui.open_url(SHORTS_URL)  # may spawn — prefer goto
    hwnd = studio()
    try:
        ui.goto(hwnd, SHORTS_URL)
    except Exception:
        pass
    time.sleep(3)
    hwnd = studio()
    ui.focus(hwnd)
    box = ui.find_control(ui.controls(hwnd), "filter", type_name="Edit")
    if not box:
        return False
    words = [w for w in clip["title"].replace(":", " ").split() if len(w) > 3]
    query = " ".join(words[1:4]) if len(words) > 2 else f"clip {int(clip['index'])}"
    ui.fill_control(hwnd, box, query)
    time.sleep(1.5)
    for item in ui.controls(hwnd):
        if (item.get("name") or "").lower() == "edit draft" and 450 < item.get("y", 0) < 900:
            ui.click(item["x"] + 40, item["y"] + 18)
            time.sleep(2.0)
            return True
    return False


def finish_details(clip: dict, when) -> None:
    hwnd = studio()
    _wait_title(hwnd)
    _type_fields(hwnd, clip)
    for _ in range(6):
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
    _schedule(studio(), when)
    _close_popups(studio())


def main() -> int:
    ui.setup_log(ROOT)
    click_cancel_leave()
    dismiss_leave_site()
    state = s.load_state()
    state["skipped"] = []
    s.save_state(state)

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
            f"{clip['title'][:50]} | {when.strftime('%Y-%m-%d %H:%M')}"
        )
        try:
            # reuse open details
            title = ui.find_control(ui.controls(studio()), "add a title", type_name="Edit")
            if title and 150 < title.get("y", 0) < 900:
                finish_details(clip, when)
            elif try_tray_edit(clip):
                finish_details(clip, when)
            else:
                upload_one(clip, when)
            mark_ok(clip, when)
            ok += 1
            log(f"OK {clip['title'][:45]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        except Exception as exc:
            fail += 1
            mark_fail(clip["clip_id"], str(exc))
            log(f"FAIL {clip['clip_id']}: {exc}")
            click_cancel_leave()
            dismiss_leave_site()
            ui._tap(ui.VK_ESCAPE)
            time.sleep(2)
        time.sleep(1.2)


if __name__ == "__main__":
    raise SystemExit(main())
