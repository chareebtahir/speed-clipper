"""Schedule the dialog that was just checked, then the other undescribed drafts."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _open_draft, _schedule, _type_fields
from post_next import _close_popups

OPEN = "19"
REST = ("18", "17", "15", "14")


def _mark(state, clip, when) -> None:
    done = set(state.get("scheduled") or [])
    done.add(clip["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
    s.save_state(state)
    ui.log.info("Scheduled %s for %s", clip["title"], stamp)


def main() -> int:
    ui.setup_log(s.ROOT)
    by_index = {
        clip["index"]: clip
        for clip in s.unique_approved()
        if clip["clip_id"].startswith("F3O5-2fmANE_") and clip["index"] in {OPEN, *REST}
    }
    state = s.load_state()
    slots = s.next_slots(1 + len(REST), state.get("used_slots") or [])
    hwnd = s.studio_hwnd()
    ui.log.info("Posting checked dialog %s", by_index[OPEN]["title"])
    _advance(hwnd)
    _schedule(hwnd, slots[0])
    _close_popups(hwnd)
    _mark(state, by_index[OPEN], slots[0])
    for clip, when in zip((by_index[index] for index in REST), slots[1:]):
        ui.log.info("Check then post %s | %s", clip["clip_id"], clip["title"])
        hwnd = s.studio_hwnd()
        _open_draft(hwnd, f"clip {int(clip['index'])}")
        _type_fields(hwnd, clip)
        _advance(hwnd)
        _schedule(hwnd, when)
        _close_popups(hwnd)
        _mark(state, clip, when)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
