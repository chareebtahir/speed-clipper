"""If a details/schedule dialog is open, finish the current draft, then batch the rest."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields, _wait_title
from post_one_by_one import _upload_one
from post_next import _close_popups

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def wait_upload_idle(timeout: float = 180) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        hwnd = s.studio_hwnd()
        ui.focus(hwnd)
        items = ui.controls(hwnd)
        blob = " ".join((it.get("name") or "").lower() for it in items)
        uploading = "uploading" in blob and "%" in blob
        title = ui.find_control(items, "add a title", type_name="Edit")
        if title and 150 < title.get("y", 0) < 900:
            log("Details form ready")
            return
        if not uploading and title:
            return
        if not uploading and ("save or publish" in blob or "schedule" in blob):
            # form may need scroll
            log("Publish UI visible, scrolling for title")
            return
        log("Waiting for upload/details...")
        time.sleep(2.0)
    log("Upload wait timed out — continuing anyway")


def mark_scheduled(clip: dict, when) -> None:
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    done.add(clip["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
    state.get("failures", {}).pop(clip["clip_id"], None)
    skipped = [x for x in (state.get("skipped") or []) if x != clip["clip_id"]]
    state["skipped"] = skipped
    s.save_state(state)


def finish_open_draft() -> bool:
    """Return True if we finished an open details form."""
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    items = ui.controls(hwnd)
    title = ui.find_control(items, "add a title", type_name="Edit")
    if not (title and 150 < title.get("y", 0) < 950):
        # try scroll
        for _ in range(6):
            ui.user32.mouse_event.argtypes = [
                __import__("ctypes").c_uint,
                __import__("ctypes").c_uint,
                __import__("ctypes").c_uint,
                __import__("ctypes").c_int,
                __import__("ctypes").c_size_t,
            ]
            ui.user32.SetCursorPos(900, 560)
            ui.user32.mouse_event(0x0800, 0, 0, 120, 0)
            time.sleep(0.2)
            items = ui.controls(hwnd)
            title = ui.find_control(items, "add a title", type_name="Edit")
            if title and 150 < title.get("y", 0) < 950:
                break
        else:
            return False

    state = s.load_state()
    done = set(state.get("scheduled") or [])
    skipped = set(state.get("skipped") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    # Prefer recently skipped (failed mid-upload)
    prefer = [c for c in clips if c["clip_id"] in skipped] or clips
    if not prefer:
        return False
    clip = prefer[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"FINISH OPEN draft as {clip['clip_id']} | {clip['title'][:60]} | {when}")
    try:
        _type_fields(hwnd, clip)
        _advance(hwnd)
        _schedule(hwnd, when)
        _close_popups(hwnd)
        mark_scheduled(clip, when)
        log(f"OK finished open {clip['title'][:50]}")
        return True
    except Exception as exc:
        log(f"FAIL finish open: {exc}")
        return False


def batch_rest() -> int:
    # clear skips so we retry
    state = s.load_state()
    state["skipped"] = []
    s.save_state(state)
    ok = fail = 0
    while True:
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        skipped = set(state.get("skipped") or [])
        clips = [
            c
            for c in s.unique_approved()
            if c["clip_id"] not in done and c["clip_id"] not in skipped
        ]
        if not clips:
            log(f"COMPLETE remaining=0 scheduled={len(done)} ok={ok} fail={fail}")
            return 0 if fail == 0 else 1
        clip = clips[0]
        when = s.next_slots(1, state.get("used_slots") or [])[0]
        log(f"UPLOAD {len(done)+1}/{len(done)+len(clips)} {clip['clip_id']} | {clip['title'][:70]}")
        try:
            _upload_one(clip, when)
            mark_scheduled(clip, when)
            ok += 1
            log(f"OK {clip['title'][:60]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        except Exception as exc:
            fail += 1
            state = s.load_state()
            state.setdefault("failures", {})[clip["clip_id"]] = str(exc)[:500]
            state.setdefault("skipped", [])
            if clip["clip_id"] not in state["skipped"]:
                state["skipped"].append(clip["clip_id"])
            s.save_state(state)
            log(f"FAIL {clip['clip_id']}: {exc}")
            # If details opened late, try finish it
            time.sleep(2)
            if finish_open_draft():
                ok += 1
                fail -= 1
            time.sleep(1.5)
        time.sleep(1.2)


def main() -> int:
    ui.setup_log(ROOT)
    wait_upload_idle()
    finish_open_draft()
    return batch_rest()


if __name__ == "__main__":
    raise SystemExit(main())
