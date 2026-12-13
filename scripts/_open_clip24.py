import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _open_draft, _schedule, _type_fields
from post_next import _close_popups

time.sleep(2)
hwnd = s.studio_hwnd()
if not hwnd:
    for handle, title, _cls in ui._windows():
        if "YouTube Studio" in title and "Chrome" in title:
            hwnd = handle
            break
ui.focus(hwnd)
_close_popups(hwnd)
clip = next(c for c in s.unique_approved() if c["clip_id"].startswith("F3O5-2fmANE_24_"))
print("clip", clip["title"])
# search filter
filt = None
for item in ui.controls(hwnd):
    if item.get("type") == "Edit" and (item.get("name") or "").lower() == "filter":
        filt = item
        break
if filt:
    ui.fill_control(hwnd, filt, "clip 24")
    time.sleep(1.5)
_open_draft(hwnd, "clip 24")
_type_fields(hwnd, clip)
_advance(hwnd)
state = s.load_state()
when = s.next_slots(1, state.get("used_slots") or [])[0]
_schedule(hwnd, when)
_close_popups(hwnd)
done = set(state.get("scheduled") or [])
done.add(clip["clip_id"])
state["scheduled"] = sorted(done)
stamp = when.strftime("%Y-%m-%d %H:%M")
if stamp not in state.setdefault("used_slots", []):
    state["used_slots"].append(stamp)
state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
s.save_state(state)
print("scheduled", stamp)
