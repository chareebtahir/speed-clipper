"""Finish the open clip_25 upload dialog that already has its title."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields
from post_next import _close_popups
from post_one_by_one import main as keep_posting

CLIP = "F3O5-2fmANE_25_527d8e"


def main() -> int:
    ui.setup_log(s.ROOT)
    clip = next(c for c in s.unique_approved() if c["clip_id"] == CLIP)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    _type_fields(hwnd, clip)
    _advance(hwnd)
    state = s.load_state()
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    _schedule(hwnd, when)
    _close_popups(hwnd)
    done = set(state.get("scheduled") or [])
    done.add(CLIP)
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": CLIP}
    state.get("failures", {}).pop(CLIP, None)
    s.save_state(state)
    ui.log.info("Scheduled %s for %s", clip["title"], stamp)
    return keep_posting()


if __name__ == "__main__":
    raise SystemExit(main())
