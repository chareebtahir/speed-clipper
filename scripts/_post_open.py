import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule
from post_next import _close_popups

CLIP = "F3O5-2fmANE_14_767670"


def main() -> int:
    ui.setup_log(s.ROOT)
    clip = next(item for item in s.unique_approved() if item["clip_id"] == CLIP)
    state = s.load_state()
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    hwnd = s.studio_hwnd()
    _advance(hwnd)
    _schedule(hwnd, when)
    _close_popups(hwnd)
    done = set(state.get("scheduled") or [])
    done.add(CLIP)
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": CLIP}
    s.save_state(state)
    print("scheduled", clip["title"], stamp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
