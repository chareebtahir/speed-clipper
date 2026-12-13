"""Open a Shorts draft by filter, fill metadata, schedule, dump visibility if needed."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields, _wait_title, _wheel
from post_next import SHORTS_URL, _close_popups, _goto_shorts

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dump(name: str) -> list[dict]:
    items = ui.controls(s.studio_hwnd())
    lines = [
        f"{it.get('type')} | {it.get('x')},{it.get('y')} | {it.get('name')}"
        for it in items
        if 120 < it.get("y", 0) < 960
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
                "draft",
                "edit",
                "next",
                "title",
                "tell viewers",
                "radio",
                "visibility",
                "jan",
                "feb",
                "mar",
                "apr",
                "may",
                "jun",
                "jul",
                "aug",
                "sep",
                "oct",
                "nov",
                "dec",
                "pm",
                "clip",
            )
        ):
            log(line)
    return items


def main() -> int:
    ui.setup_log(ROOT)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    clip = clips[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"DRAFT {clip['clip_id']} | {clip['title'][:60]} | {when}")

    hwnd = _goto_shorts(s.studio_hwnd())
    _close_popups(hwnd)
    time.sleep(1.0)
    dump("shorts_list")

    # Filter drafts
    box = ui.find_control(ui.controls(hwnd), "filter", type_name="Edit")
    if not box:
        log("no filter")
        return 1
    for query in ("hugs", f"clip {int(clip['index'])}", "draft"):
        ui.fill_control(hwnd, box, query)
        time.sleep(1.5)
        items = dump(f"filter_{query.replace(' ', '_')}")
        edit = None
        for item in items:
            if (item.get("name") or "").lower() == "edit draft" and 400 < item.get("y", 0) < 900:
                edit = item
                break
        if edit:
            log(f"Opening draft via filter={query!r}")
            ui.click(edit["x"] + 40, edit["y"] + 18)
            time.sleep(2.5)
            break
    else:
        log("No Edit draft found — will need fresh upload")
        return 2

    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    _wait_title(hwnd)
    dump("draft_details")
    _type_fields(hwnd, clip)
    dump("after_fields")
    for i in range(5):
        items = ui.controls(hwnd)
        names = " ".join((it.get("name") or "").lower() for it in items)
        if "click to expand" in names or (
            "schedule" in names and any(m in names for m in ("public", "private", "unlisted", "visibility"))
        ):
            dump(f"visibility_{i}")
            break
        nxt = None
        for item in items:
            if item.get("type") == "Button" and (item.get("name") or "").strip().lower() == "next" and 500 < item.get("y", 0) < 920:
                nxt = item
                break
        if not nxt:
            dump(f"no_next_{i}")
            break
        s._click_item(nxt)
        time.sleep(1.3)
        dump(f"after_next_{i}")

    dump("pre_schedule")
    try:
        _schedule(hwnd, when)
        log("SCHEDULE OK")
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
    s.save_state(state)
    _close_popups(hwnd)
    log(f"OK {stamp} PKT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
