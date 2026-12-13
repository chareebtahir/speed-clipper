"""Expand the Uploads complete tray and schedule each clip from Edit video."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields
from post_next import _close_popups, _edit_from_tray, _expand_tray, _post_batch

INDEXES = ("25", "26", "27", "28", "29")


def main() -> int:
    ui.setup_log(s.ROOT)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    _close_popups(hwnd)
    _expand_tray(hwnd)
    time.sleep(0.8)
    # dump tray
    for item in ui.controls(hwnd):
        name = (item.get("name") or "")
        if "edit video" in name.lower() or name.lower().startswith("clip_"):
            print(name, item.get("y"), flush=True)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [
        c
        for c in s.unique_approved()
        if c["clip_id"].startswith("F3O5-2fmANE_") and c["index"] in INDEXES and c["clip_id"] not in done
    ]
    clips.sort(key=lambda c: int(c["index"]))
    slots = s.next_slots(len(clips), state.get("used_slots") or [])
    for clip, when in zip(clips, slots):
        ui.log.info("Tray edit %s | %s", clip["clip_id"], clip["title"])
        hwnd = s.studio_hwnd()
        _expand_tray(hwnd)
        _edit_from_tray(hwnd, clip)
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
    while True:
        state = s.load_state()
        left = [c for c in s.unique_approved() if c["clip_id"] not in set(state.get("scheduled") or [])][:5]
        if not left:
            ui.log.info("Nothing left to post")
            return 0
        _post_batch(left)


if __name__ == "__main__":
    raise SystemExit(main())
