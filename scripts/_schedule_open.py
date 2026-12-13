"""Schedule the visibility dialog that is already open."""
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

when = datetime.fromisoformat(sys.argv[1]).replace(tzinfo=s.PKT)
clip_id = sys.argv[2]
hwnd = s.studio_hwnd()
ui.focus(hwnd)
expand = None
for item in ui.controls(hwnd):
    if item.get("type") == "Button" and (item.get("name") or "").lower() == "click to expand" and 200 < item.get("y", 0) < 900:
        expand = item
        break
print("expand", expand)
if expand:
    s._click_item(expand)
    time.sleep(0.7)
s._set_when(hwnd, when)
time.sleep(0.4)
button = None
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip().lower()
    if item.get("type") == "Button" and name in {"schedule", "save"} and 700 < item.get("y", 0) < 900:
        button = item
print("button", button)
if not button or (button.get("name") or "").lower() != "schedule":
    raise SystemExit("schedule button not ready")
s._click_item(button)
s._confirm_scheduled(hwnd)
ui.focus(hwnd)
ui._tap(ui.VK_ESCAPE)
state = s.load_state()
done = set(state.get("scheduled") or [])
done.add(clip_id)
state["scheduled"] = sorted(done)
stamp = when.strftime("%Y-%m-%d %H:%M")
slots = state.setdefault("used_slots", [])
if stamp not in slots:
    slots.append(stamp)
state["last"] = {"title": clip_id, "when": stamp + " PKT", "clip_id": clip_id}
s.save_state(state)
print("scheduled", clip_id, stamp)
