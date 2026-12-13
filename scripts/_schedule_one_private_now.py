"""Finish scheduling the open Private Short (visibility dialog already reachable)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _schedule
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dump(tag: str) -> None:
    log(f"--- {tag}")
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if any(
            k in n
            for k in (
                "schedule",
                "public",
                "private",
                "unlisted",
                "save",
                "publish",
                "cancel",
                "done",
                "share",
                "date",
                "expand",
            )
        ) or it.get("type") == "RadioButton":
            log(
                f"{it.get('type'):12} y={it.get('y', 0):4} x={it.get('x', 0):4} "
                f"{(it.get('name') or '')[:70]}"
            )


def click_named(name: str, types: set[str] | None = None, pred=None) -> bool:
    name = name.lower()
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if n != name:
            continue
        if types and it.get("type") not in types:
            continue
        if pred and not pred(it):
            continue
        ui.click(it["x"] + max(it.get("w", 20) // 2, 8), it["y"] + max(it.get("h", 16) // 2, 6))
        time.sleep(0.9)
        return True
    return False


def close_share() -> None:
    for _ in range(3):
        names = " ".join((it.get("name") or "").lower() for it in ui.controls(studio()))
        if "share video privately" not in names:
            return
        # Prefer Cancel inside the share dialog (higher y near bottom)
        cancels = [
            it
            for it in ui.controls(studio())
            if it.get("type") == "Button" and (it.get("name") or "").strip().lower() == "cancel"
        ]
        if cancels:
            it = max(cancels, key=lambda c: c.get("y", 0))
            ui.click(it["x"] + it.get("w", 40) // 2, it["y"] + it.get("h", 20) // 2)
            time.sleep(0.8)
        else:
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.5)
    dismiss_leave_site()


def ensure_visibility_open() -> None:
    items = ui.controls(studio())
    radios = {
        (it.get("name") or "").strip().lower()
        for it in items
        if it.get("type") == "RadioButton"
    }
    if radios & {"public", "private", "unlisted", "schedule"}:
        return
    # Click Private cell
    for it in items:
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "DataItem" and n == "private" and it.get("x", 0) > 900 and 450 < it.get("y", 0) < 900:
            ui.click(it["x"] + 40, it["y"] + 14)
            time.sleep(1.0)
            break
    # Save or publish
    for it in ui.controls(studio()):
        n = (it.get("name") or "").lower()
        if "save or publish" in n:
            ui.click(it["x"] + 50, it["y"] + max(it.get("h", 16) // 2, 8))
            time.sleep(1.0)
            break


def main() -> int:
    ui.setup_log(ROOT)
    ui.focus(studio())
    close_share()
    dump("after_close_share")
    ensure_visibility_open()
    dump("visibility")

    when = s.next_slots(1, s.load_state().get("used_slots") or [])[0]
    log(f"SLOT {when.strftime('%Y-%m-%d %H:%M')} PKT")
    try:
        _schedule(studio(), when)
    except Exception as exc:
        log(f"schedule helper failed: {exc}")
        dump("fail")
        # Manual: click Schedule text/radio then date flow via helper pieces
        # Click Schedule option
        sched = [
            it
            for it in ui.controls(studio())
            if (it.get("name") or "").strip().lower() == "schedule"
            and it.get("type") in {"Text", "RadioButton"}
            and 300 < it.get("y", 0) < 950
        ]
        if not sched:
            return 1
        opt = max(sched, key=lambda it: it.get("y", 0))
        ui.click(opt["x"] + 24, opt["y"] + 10)
        time.sleep(1.0)
        dump("after_schedule_opt")
        try:
            _schedule(studio(), when)
        except Exception as exc2:
            log(f"retry failed: {exc2}")
            return 1

    state = s.load_state()
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {
        "title": "Speed: It's what he hugs",
        "when": stamp + " PKT",
        "clip_id": "private-hugs",
    }
    s.save_state(state)
    log(f"OK scheduled @ {stamp} PKT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
