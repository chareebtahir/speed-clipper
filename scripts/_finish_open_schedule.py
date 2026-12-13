"""Finish the currently open Visibility/Schedule draft using open_draft.json."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _schedule
from post_next import _close_popups
from _studio_helpers import studio

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ui.setup_log(ROOT)
    meta = json.loads((ROOT / "output" / "open_draft.json").read_text(encoding="utf-8"))
    when = datetime.fromisoformat(meta["when"])
    hwnd = studio()
    ui.focus(hwnd)
    print(f"SCHEDULE {meta['clip_id']} @ {when}", flush=True)
    _schedule(hwnd, when)
    _close_popups(hwnd)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    done.add(meta["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": meta["title"], "when": stamp + " PKT", "clip_id": meta["clip_id"]}
    state["skipped"] = [x for x in (state.get("skipped") or []) if x != meta["clip_id"]]
    state.get("failures", {}).pop(meta["clip_id"], None)
    s.save_state(state)
    print(f"OK {meta['title'][:60]} @ {stamp} PKT", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
