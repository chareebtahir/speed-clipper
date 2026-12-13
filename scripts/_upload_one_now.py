"""Upload one remaining Short — navigate in-place, UIA invoke Select files."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _schedule, _type_fields, _wait_title
from post_next import _close_popups
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dismiss_strays() -> None:
    import ctypes

    user32 = ctypes.windll.user32
    for hwnd, title, cls in ui._windows():
        low = (title or "").lower()
        if cls == "#32770" and ui._is_file_picker_title(title):
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.15)
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.3)
    dismiss_leave_site()


def mark_ok(clip: dict, when) -> None:
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    done.add(clip["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
    state.get("failures", {}).pop(clip["clip_id"], None)
    state["skipped"] = [x for x in (state.get("skipped") or []) if x != clip["clip_id"]]
    s.save_state(state)


def mark_fail(clip_id: str, err: str) -> None:
    state = s.load_state()
    state.setdefault("failures", {})[clip_id] = err[:500]
    state.setdefault("skipped", [])
    if clip_id not in state["skipped"]:
        state["skipped"].append(clip_id)
    s.save_state(state)


def go_upload(hwnd: int) -> int:
    ui.focus(hwnd)
    url = ui.UPLOAD_URL
    ui.set_clipboard(url)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.25)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    time.sleep(0.1)
    ui.paste_text(url)
    time.sleep(0.25)
    ui._tap(ui.VK_RETURN)
    for _ in range(40):
        time.sleep(0.8)
        hwnd = studio()
        ui.focus(hwnd)
        try:
            btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
        except Exception:
            btn = None
        if btn and 200 < btn.get("y", 0) < 950:
            return hwnd
    raise TimeoutError("Select files never appeared")


def upload_one(clip: dict, when) -> None:
    dismiss_strays()
    dismiss_leave_site()
    hwnd = studio()
    ui.focus(hwnd)
    _close_popups(hwnd)
    hwnd = go_upload(hwnd)
    dismiss_leave_site()

    # Invoke Select files via UIA
    if not ui.invoke_button(hwnd, "Select files"):
        btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
        if not btn:
            raise TimeoutError("Select files missing")
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)

    dialog = None
    for _ in range(50):
        dismiss_leave_site()
        dialog = ui.file_dialog()
        if dialog:
            break
        # re-invoke once if still no dialog after a few tries
        if _ == 12:
            ui.invoke_button(studio(), "Select files")
        time.sleep(0.35)
    if not dialog:
        raise TimeoutError("Open dialog did not appear")

    ui.choose_file(Path(clip["video"]), timeout=30)
    time.sleep(2.5)
    hwnd = studio()
    ui.focus(hwnd)
    _wait_title(hwnd)
    _type_fields(hwnd, clip)
    for _ in range(5):
        hwnd = studio()
        items = ui.controls(hwnd)
        names = " ".join((it.get("name") or "").lower() for it in items)
        if "click to expand" in names or (
            "schedule" in names and any(x in names for x in ("public", "private", "unlisted"))
        ):
            break
        nxt = None
        for item in items:
            if (
                item.get("type") == "Button"
                and (item.get("name") or "").strip().lower() == "next"
                and 500 < item.get("y", 0) < 920
            ):
                nxt = item
                break
        if not nxt:
            break
        s._click_item(nxt)
        time.sleep(1.2)
    _schedule(hwnd, when)
    _close_popups(hwnd)


def main() -> int:
    ui.setup_log(ROOT)
    state = s.load_state()
    state["skipped"] = []
    s.save_state(state)
    done = set(state.get("scheduled") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    if not clips:
        log("nothing left")
        return 0
    clip = clips[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"ONE {clip['clip_id']} | {clip['title'][:60]} | {when}")
    try:
        upload_one(clip, when)
        mark_ok(clip, when)
        log(f"OK {when.strftime('%Y-%m-%d %H:%M')} PKT")
        return 0
    except Exception as exc:
        mark_fail(clip["clip_id"], str(exc))
        log(f"FAIL: {exc}")
        dismiss_strays()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
