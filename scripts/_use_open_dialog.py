"""Use the already-open file dialog for the next clip, then keep posting."""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields, _wait_title
from post_next import _close_popups
from post_one_by_one import main as keep_posting

# Close leftover explorer / RDP
for hwnd, title, cls in ui._windows():
    low = title.lower()
    if "remote desktop" in low:
        ui.user32.PostMessageW(hwnd, 0x0010, 0, 0)
    if cls == "CabinetWClass" and "file explorer" in low:
        ui.user32.PostMessageW(hwnd, 0x0010, 0, 0)
time.sleep(0.5)

state = s.load_state()
done = set(state.get("scheduled") or [])
clip = next(c for c in s.unique_approved() if c["clip_id"] not in done)
video = Path(clip["video"])
print("next", clip["clip_id"], clip["title"])

dialog = ui.file_dialog()
if not dialog:
    hwnd = s.ensure_picker(0)
    ui.focus(hwnd)
    btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
    if btn:
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
        time.sleep(1.5)
    dialog = ui.file_dialog()
if not dialog:
    raise SystemExit("no open dialog")

edit = ui._find_edit(dialog)
if not edit:
    raise SystemExit("no filename edit")
buf = ctypes.create_unicode_buffer(str(video))
ui.user32.SendMessageW(edit, ui.WM_SETTEXT, 0, ctypes.cast(buf, ctypes.c_void_p))
time.sleep(0.3)
ui.user32.SendMessageW(dialog, ui.WM_COMMAND, ui.IDOK, 0)
time.sleep(3)

hwnd = s.studio_hwnd()
ui.focus(hwnd)
_wait_title(hwnd)
_type_fields(hwnd, clip)
_advance(hwnd)
when = s.next_slots(1, state.get("used_slots") or [])[0]
_schedule(hwnd, when)
_close_popups(hwnd)
done.add(clip["clip_id"])
state["scheduled"] = sorted(done)
stamp = when.strftime("%Y-%m-%d %H:%M")
if stamp not in state.setdefault("used_slots", []):
    state["used_slots"].append(stamp)
state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
state.get("failures", {}).pop(clip["clip_id"], None)
s.save_state(state)
print("scheduled", stamp)
raise SystemExit(keep_posting())
