"""Finish the currently open Details dialog: title, description, tags, schedule."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields, _wait_title, _wheel
from post_next import _close_popups

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dump(name: str) -> None:
    items = ui.controls(s.studio_hwnd())
    lines = [
        f"{it.get('type')} | {it.get('x')},{it.get('y')} | {it.get('name')}"
        for it in items
        if 150 < it.get("y", 0) < 950
    ]
    (ROOT / "output" / f"step_{name}.txt").write_text("\n".join(lines), encoding="utf-8")
    for line in lines:
        low = line.lower()
        if any(
            k in low
            for k in (
                "schedule",
                "public",
                "private",
                "expand",
                "jan ",
                "feb ",
                "mar ",
                "apr ",
                "may ",
                "jun ",
                "jul ",
                "aug ",
                "sep ",
                "oct ",
                "nov ",
                "dec ",
                "pm",
                "next",
                "title",
                "tell viewers",
                "radio",
                "visibility",
            )
        ):
            log(line)


def main() -> int:
    ui.setup_log(ROOT)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    clip = clips[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"FINISH {clip['clip_id']} | {clip['title'][:60]} | {when}")

    try:
        _wait_title(hwnd)
    except TimeoutError:
        log("No title box — abort")
        dump("no_title")
        return 1

    _type_fields(hwnd, clip)
    dump("after_fields")
    _advance(hwnd)
    time.sleep(1.2)
    dump("after_next")
    # Keep advancing until visibility/schedule controls show
    for i in range(4):
        items = ui.controls(hwnd)
        names = " ".join((it.get("name") or "").lower() for it in items)
        if "click to expand" in names or ("schedule" in names and "visibility" in names):
            break
        nxt = ui.find_control(items, "next", type_name="Button")
        if nxt and 500 < nxt.get("y", 0) < 920:
            s._click_item(nxt)
            time.sleep(1.2)
            dump(f"next_{i}")
        else:
            break

    dump("pre_schedule")
    try:
        _schedule(hwnd, when)
    except Exception as exc:
        log(f"SCHEDULE FAIL: {exc}")
        dump("schedule_fail")
        return 1

    done.add(clip["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
    state.get("failures", {}).pop(clip["clip_id"], None)
    s.save_state(state)
    _close_popups(hwnd)
    log(f"OK {stamp} PKT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
