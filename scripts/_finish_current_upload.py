"""Dismiss Cancel-upload prompt, fill metadata, schedule the in-progress Short."""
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


def dismiss_cancel_upload() -> None:
    hwnd = studio()
    ui.focus(hwnd)
    for _ in range(5):
        items = ui.controls(hwnd)
        # Prefer the dialog Close that cancels the cancel prompt
        for item in items:
            name = (item.get("name") or "").strip().lower()
            if item.get("type") != "Button":
                continue
            # "Close" next to Cancel upload in the prompt
            if name == "close" and 1100 < item.get("x", 0) < 1300 and 600 < item.get("y", 0) < 750:
                ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
                time.sleep(0.8)
                log("Dismissed Cancel-upload prompt via Close")
                return
        # Escape
        ui._tap(ui.VK_ESCAPE)
        time.sleep(0.5)
        items = ui.controls(hwnd)
        if not any("cancel upload" in (it.get("name") or "").lower() for it in items):
            return


def wait_title(timeout: float = 120) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        hwnd = studio()
        ui.focus(hwnd)
        dismiss_cancel_upload()
        box = ui.find_control(ui.controls(hwnd), "add a title", type_name="Edit")
        if box and 150 < box.get("y", 0) < 900:
            return
        time.sleep(1.0)
    raise TimeoutError("Title box missing")


def main() -> int:
    ui.setup_log(ROOT)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    # Prefer the one we just tried
    prefer_id = "mskEXYqt9ak_02_99d332"
    clips = sorted(clips, key=lambda c: 0 if c["clip_id"] == prefer_id else 1)
    clip = clips[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"FINISH {clip['clip_id']} | {clip['title'][:55]} | {when}")

    try:
        dismiss_cancel_upload()
        wait_title()
        hwnd = studio()
        _type_fields(hwnd, clip)
        for _ in range(6):
            hwnd = studio()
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
            time.sleep(1.3)
        # Wait upload high enough before schedule if needed
        for _ in range(40):
            items = ui.controls(studio())
            blob = " ".join((it.get("name") or "").lower() for it in items)
            if "uploading" in blob and "%" in blob:
                log("Waiting upload...")
                time.sleep(3)
                continue
            break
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
