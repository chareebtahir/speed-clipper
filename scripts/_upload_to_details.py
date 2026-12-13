"""Upload one clip and fill details only — leave dialog open on Details."""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _type_fields, _wait_title
from post_next import _close_popups
from _studio_helpers import dismiss_leave_site, studio
from _upload_remaining import ensure_select_files, dismiss_cancel, close_open_upload, wait_upload_ready

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def main() -> int:
    ui.setup_log(ROOT)
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    if not clips:
        log("none left")
        return 0
    clip = clips[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"DETAILS {clip['clip_id']} | {clip['title'][:55]} | slot {when}")

    dismiss_leave_site()
    hwnd = studio()
    ctypes.windll.user32.ShowWindow(hwnd, 3)
    time.sleep(0.4)
    hwnd = studio()
    ui.focus(hwnd)
    _close_popups(hwnd)
    dismiss_cancel(hwnd)
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").lower()
        if item.get("type") == "Edit" and "add a title" in name:
            close_open_upload(hwnd)
            break
    hwnd = ensure_select_files(hwnd)
    if not ui.invoke_button(hwnd, "Select files"):
        btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
        if not btn:
            raise TimeoutError("Select files missing")
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
    dialog = None
    for i in range(55):
        dialog = ui.file_dialog()
        if dialog:
            break
        if i in {10, 22}:
            ui.invoke_button(studio(), "Select files")
        time.sleep(0.35)
    if not dialog:
        raise TimeoutError("Open dialog missing")
    ui.choose_file(Path(clip["video"]), timeout=35)
    time.sleep(2.5)
    hwnd = studio()
    _wait_title(hwnd)
    _type_fields(hwnd, clip)
    wait_upload_ready(hwnd, timeout=120)
    # Persist intended match for the next schedule step
    (ROOT / "output" / "open_draft.json").write_text(
        __import__("json").dumps(
            {"clip_id": clip["clip_id"], "title": clip["title"], "when": when.isoformat()},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    log("READY_ON_DETAILS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
