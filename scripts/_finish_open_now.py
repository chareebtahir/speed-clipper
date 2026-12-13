"""Finish the currently open Studio upload draft: Next → Schedule."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _schedule
from post_next import _close_popups
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def advance_to_visibility(hwnd: int) -> int:
    for _ in range(10):
        hwnd = studio()
        items = ui.controls(hwnd)
        names = " ".join((it.get("name") or "").lower() for it in items)
        if "click to expand" in names or (
            "schedule" in names and any(x in names for x in ("public", "private", "unlisted"))
        ):
            # Prefer true visibility radios
            radios = [it for it in items if it.get("type") == "RadioButton"]
            if any((it.get("name") or "").lower() in {"public", "private", "unlisted"} for it in radios):
                return hwnd
        nxt = None
        for item in items:
            if (
                item.get("type") == "Button"
                and (item.get("name") or "").strip().lower() == "next"
                and 500 < item.get("y", 0) < 980
            ):
                nxt = item
                break
        if not nxt:
            break
        s._click_item(nxt)
        time.sleep(1.4)
    return hwnd


def match_clip(title_hint: str):
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    for c in s.unique_approved():
        if c["clip_id"] in done:
            continue
        if c["title"][:25].lower() in title_hint.lower() or title_hint[:25].lower() in c["title"].lower():
            return c
    return None


def main() -> int:
    ui.setup_log(ROOT)
    hwnd = studio()
    ui.focus(hwnd)
    dismiss_leave_site()
    _close_popups(hwnd)

    items = ui.controls(hwnd)
    title_hint = ""
    for it in items:
        n = it.get("name") or ""
        if it.get("type") == "Edit" and "title" in n.lower():
            title_hint = n
            break
    # Window / page often has title in tab or saved text
    for h, t, _c in ui._windows():
        if h == hwnd:
            title_hint = title_hint or t
            break

    clip = match_clip(title_hint) or match_clip("How was like my numbers")
    if not clip:
        # Fall back to first remaining
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        left = [c for c in s.unique_approved() if c["clip_id"] not in done]
        clip = left[0] if left else None
    if not clip:
        log("No remaining clip to match")
        return 1

    when = s.next_slots(1, s.load_state().get("used_slots") or [])[0]
    log(f"FINISH {clip['clip_id']} | {clip['title'][:55]} | {when.strftime('%Y-%m-%d %H:%M')}")

    hwnd = advance_to_visibility(hwnd)
    _schedule(hwnd, when)
    _close_popups(hwnd)

    state = s.load_state()
    done = set(state.get("scheduled") or [])
    done.add(clip["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
    state["skipped"] = [x for x in (state.get("skipped") or []) if x != clip["clip_id"]]
    state.get("failures", {}).pop(clip["clip_id"], None)
    s.save_state(state)
    log(f"OK {clip['title'][:50]} @ {stamp} PKT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
