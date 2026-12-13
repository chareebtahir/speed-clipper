"""Wait for the in-progress tray (clips 25-29), then schedule them and keep posting."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _open_draft, _schedule, _type_fields
from post_next import SHORTS_URL, _close_popups, _goto_shorts, _post_batch

INDEXES = ("25", "26", "27", "28", "29")


def wait_tray() -> None:
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    deadline = time.time() + 900
    while time.time() < deadline:
        names = [(item.get("name") or "").lower() for item in ui.controls(hwnd)]
        blob = " | ".join(names)
        ready = sum(1 for i in INDEXES if any(f"clip_{i}" in n and "100%" in n for n in names))
        header = next((n for n in names if n.startswith("upload")), "")
        print(f"{header} | ready {ready}/5", flush=True)
        if "uploads complete" in blob or ready >= 5:
            return
        time.sleep(5)
    raise TimeoutError("tray still uploading")


def finish_batch() -> None:
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [
        c
        for c in s.unique_approved()
        if c["clip_id"].startswith("F3O5-2fmANE_") and c["index"] in INDEXES and c["clip_id"] not in done
    ]
    clips.sort(key=lambda c: int(c["index"]))
    slots = s.next_slots(len(clips), state.get("used_slots") or [])
    hwnd = _goto_shorts(s.studio_hwnd())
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


def main() -> int:
    ui.setup_log(s.ROOT)
    wait_tray()
    finish_batch()
    while True:
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        clips = [c for c in s.unique_approved() if c["clip_id"] not in done][:5]
        if not clips:
            ui.log.info("Nothing left to post")
            return 0
        _post_batch(clips)


if __name__ == "__main__":
    raise SystemExit(main())
