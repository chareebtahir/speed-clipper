"""Upload approved Shorts one at a time: fill title/description as soon as Details opens."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields, _wait_title
from post_next import _close_popups


def _upload_one(clip: dict, when) -> None:
    hwnd = s.ensure_picker(0)
    _close_popups(hwnd)
    ui.log.info("Upload %s | %s", clip["clip_id"], clip["title"])
    last_err = None
    for attempt in range(3):
        hwnd = s.studio_hwnd() or hwnd
        ui.focus(hwnd)
        btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
        if not btn:
            hwnd = s.ensure_picker(hwnd)
            btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
        if not btn:
            last_err = TimeoutError("Select files button missing")
            time.sleep(1)
            continue
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
        try:
            ui.choose_file(Path(clip["video"]), timeout=45)
            break
        except TimeoutError as exc:
            last_err = exc
            ui.log.warning("Picker miss attempt %d: %s", attempt + 1, exc)
            time.sleep(1.2)
    else:
        raise last_err or TimeoutError("The file picker did not open")
    time.sleep(2.0)
    hwnd = s.studio_hwnd() or hwnd
    ui.focus(hwnd)
    _wait_title(hwnd)
    _type_fields(hwnd, clip)
    _advance(hwnd)
    _schedule(hwnd, when)
    _close_popups(hwnd)


def main() -> int:
    ui.setup_log(s.ROOT)
    while True:
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
        if not clips:
            ui.log.info("Nothing left to post")
            return 0
        clip = clips[0]
        when = s.next_slots(1, state.get("used_slots") or [])[0]
        try:
            _upload_one(clip, when)
        except Exception as exc:
            ui.log.exception("Failed %s: %s", clip["clip_id"], exc)
            state.setdefault("failures", {})[clip["clip_id"]] = str(exc)[:500]
            s.save_state(state)
            return 1
        done.add(clip["clip_id"])
        state["scheduled"] = sorted(done)
        stamp = when.strftime("%Y-%m-%d %H:%M")
        if stamp not in state.setdefault("used_slots", []):
            state["used_slots"].append(stamp)
        state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
        state.get("failures", {}).pop(clip["clip_id"], None)
        s.save_state(state)
        ui.log.info("Scheduled %s for %s", clip["title"], stamp)
        time.sleep(1.5)


if __name__ == "__main__":
    raise SystemExit(main())
