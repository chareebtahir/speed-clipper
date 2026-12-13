"""Finish open Studio Visibility dialog: wait for processing, click Schedule."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dismiss_cancel() -> None:
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "close" and 400 < it.get("y", 0) < 950:
            # Prefer Close over Cancel upload
            names = " ".join((x.get("name") or "").lower() for x in ui.controls(studio()))
            if "cancel upload" in names:
                ui.click(it["x"] + it.get("w", 40) // 2, it["y"] + 10)
                time.sleep(0.8)
                log("dismissed Cancel upload via Close")
                return


def schedule_btn():
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "schedule" and it.get("x", 0) > 900 and 700 < it.get("y", 0) < 1050:
            return it
    return None


def mark_clip(title_hint: str, when_stamp: str = "2027-01-12 14:00") -> None:
    state = s.load_state()
    # Best-effort match against remaining approved titles
    for c in s.unique_approved():
        if c["clip_id"] in (state.get("scheduled") or []):
            continue
        core = "".join(ch for ch in c["title"].lower() if ch.isascii())
        hint = "".join(ch for ch in title_hint.lower() if ch.isascii())
        if core[2:28] and core[2:28] in hint:
            done = set(state.get("scheduled") or [])
            done.add(c["clip_id"])
            state["scheduled"] = sorted(done)
            if when_stamp not in state.setdefault("used_slots", []):
                state["used_slots"].append(when_stamp)
            state["last"] = {"title": c["title"], "when": when_stamp + " PKT", "clip_id": c["clip_id"]}
            state.get("failures", {}).pop(c["clip_id"], None)
            s.save_state(state)
            log(f"marked {c['clip_id']}")
            return
    log("could not match clip id; schedule_state unchanged")


def main() -> int:
    ui.setup_log(ROOT)
    ui.focus(studio())
    dismiss_cancel()
    hint = ""
    for it in ui.controls(studio()):
        n = it.get("name") or ""
        if "#shorts" in n.lower() and ("kai:" in n.lower() or "speed:" in n.lower()):
            hint = n
            break
    log(f"hint={hint[:80]}")

    deadline = time.time() + 480
    while time.time() < deadline:
        dismiss_cancel()
        hwnd = studio()
        ui.focus(hwnd)
        names = " ".join((it.get("name") or "").lower() for it in ui.controls(hwnd))
        if "video scheduled" in names or "got it" in names:
            try:
                s._confirm_scheduled(hwnd)
            except Exception:
                pass
            mark_clip(hint)
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.4)
            dismiss_leave_site()
            log("OK already confirmed")
            return 0
        btn = schedule_btn()
        if not btn:
            log("no Schedule btn yet")
            time.sleep(3.0)
            continue
        log(f"try Schedule y={btn.get('y')}")
        s._click_item(btn)
        time.sleep(1.8)
        try:
            s._confirm_scheduled(hwnd)
            mark_clip(hint)
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.4)
            dismiss_leave_site()
            log("OK scheduled")
            return 0
        except Exception as exc:
            log(f"not yet: {exc}")
            time.sleep(4.0)
    log("TIMEOUT")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
