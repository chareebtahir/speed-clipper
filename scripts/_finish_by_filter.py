"""Finish drafts by filtering the Shorts list for each clip_XX filename."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _open_draft, _schedule, _type_fields, _wheel
from post_next import SHORTS_URL, _close_popups, _goto_shorts, _post_batch

INDEXES = tuple(sys.argv[1:]) or ("25", "26", "27", "28", "29")


def _filter(hwnd: int, text: str) -> None:
    box = None
    for item in ui.controls(hwnd):
        if item.get("type") == "Edit" and (item.get("name") or "").lower() == "filter" and 300 < item.get("y", 0) < 600:
            box = item
            break
    if not box:
        raise TimeoutError("Filter box missing")
    ui.fill_control(hwnd, box, text)
    time.sleep(1.2)


def _open_filtered(hwnd: int, index: str) -> None:
    label = f"clip {int(index)}"
    _filter(hwnd, f"clip {int(index)}")
    for _ in range(10):
        row = None
        for item in ui.controls(hwnd):
            name = (item.get("name") or "").lower()
            if name.startswith("video thumbnail:") and label in name and 450 < item.get("y", 0) < 780:
                row = item
                break
        if row:
            edit = None
            for item in ui.controls(hwnd):
                if (item.get("name") or "").lower() == "edit draft" and abs(item.get("y", 0) - row["y"]) < 40:
                    edit = item
                    break
            if edit:
                ui.click(edit["x"] + 40, edit["y"] + 30)
                time.sleep(1.8)
                return
        _wheel(-1)
    # fallback to generic opener
    _open_draft(hwnd, label)


def main() -> int:
    ui.setup_log(s.ROOT)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [
        c
        for c in s.unique_approved()
        if c["clip_id"].startswith("F3O5-2fmANE_") and c["index"] in INDEXES and c["clip_id"] not in done
    ]
    clips.sort(key=lambda c: int(c["index"]))
    if not clips:
        ui.log.info("Nothing in this batch")
    else:
        slots = s.next_slots(len(clips), state.get("used_slots") or [])
        hwnd = _goto_shorts(s.studio_hwnd())
        _close_popups(hwnd)
        for clip, when in zip(clips, slots):
            ui.log.info("Check then post %s | %s", clip["clip_id"], clip["title"])
            hwnd = s.studio_hwnd()
            _open_filtered(hwnd, clip["index"])
            _type_fields(hwnd, clip)
            _advance(hwnd)
            _schedule(hwnd, when)
            _close_popups(hwnd)
            done.add(clip["clip_id"])
            state["scheduled"] = sorted(done)
            stamp = when.strftime("%Y-%m-%d %H:%M")
            if stamp not in state.setdefault("used_slots", []):
                state["used_slots"].append(stamp)
            state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
            s.save_state(state)
            ui.log.info("Scheduled %s for %s", clip["title"], stamp)
            ui.open_url(SHORTS_URL)
            time.sleep(2)
    while True:
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        next_clips = [c for c in s.unique_approved() if c["clip_id"] not in done][:5]
        if not next_clips:
            ui.log.info("Nothing left to post")
            return 0
        _post_batch(next_clips)


if __name__ == "__main__":
    raise SystemExit(main())
