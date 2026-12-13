"""Add a checked title and description, then schedule the five drafts that uploaded with no description."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _open_draft, _schedule, _type_fields
from post_next import _close_popups

INDEXES = tuple(sys.argv[1:]) or ("14", "15", "17", "18", "19")


def main() -> int:
    ui.setup_log(s.ROOT)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [
        clip
        for clip in s.unique_approved()
        if clip["index"] in INDEXES and clip["clip_id"].startswith("F3O5-2fmANE_") and clip["clip_id"] not in done
    ]
    clips.sort(key=lambda clip: int(clip["index"]))
    slots = s.next_slots(len(clips), state.get("used_slots") or [])
    hwnd = s.studio_hwnd()
    _close_popups(hwnd)
    for clip, when in zip(clips, slots):
        ui.log.info("Check then post %s | %s", clip["clip_id"], clip["title"])
        hwnd = s.studio_hwnd()
        _open_draft(hwnd, f"clip {int(clip['index'])}")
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
