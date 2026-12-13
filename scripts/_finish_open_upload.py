"""Finish the upload dialog already open for the 3:00 PM Short, with its own title."""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

CLIP_ID = "F3O5-2fmANE_03_57701c"


def main() -> int:
    ui.setup_log(s.ROOT)
    clip = next(item for item in s.unique_approved() if item["clip_id"] == CLIP_ID)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    ui.log.info("Fixing open upload %s -> %s", CLIP_ID, clip["title"])
    ui.click_control(hwnd, "details", type_name="TabItem", timeout=15)
    time.sleep(1.0)
    s._fill_details(hwnd, clip)
    ui.click_control(hwnd, "visibility", type_name="TabItem", timeout=15)
    time.sleep(0.8)
    when = datetime(2026, 11, 21, 15, 0, tzinfo=s.PKT)
    items = ui.controls(hwnd)
    if not ui.find_control(items, "november 21, 2026 at 3:00"):
        expand = ui.find_control(items, "click to expand", type_name="Button")
        if expand and expand.get("y", 0) > 860:
            expand = s._onscreen(hwnd, lambda found: ui.find_control(found, "click to expand", type_name="Button"))
        if expand:
            s._click_item(expand)
            time.sleep(0.5)
        s._set_when(hwnd, when)
    ui.click_control(hwnd, "schedule", type_name="Button", timeout=20)
    s._confirm_scheduled(hwnd)
    ui.focus(hwnd)
    ui._tap(ui.VK_ESCAPE)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    done.add(CLIP_ID)
    state["scheduled"] = sorted(done)
    slots = state.setdefault("used_slots", [])
    stamp = "2026-11-21 15:00"
    if stamp not in slots:
        slots.append(stamp)
    state["last"] = {"title": clip["title"], "when": "2026-11-21 15:00 PKT", "clip_id": CLIP_ID}
    state.get("failures", {}).pop(CLIP_ID, None)
    s.save_state(state)
    ui.log.info("Scheduled open upload as %s", clip["title"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
