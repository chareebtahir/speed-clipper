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
s._set_when(hwnd, when)
time.sleep(0.3)
button = None
for item in ui.controls(hwnd):
    if item.get("type") == "Button" and (item.get("name") or "").strip().lower() == "schedule" and item.get("y", 0) > 600:
        button = item
        break
print("button", button)
if not button:
    raise SystemExit(1)
s._click_item(button)
s._confirm_scheduled(hwnd)
state = s.load_state()
done = set(state.get("scheduled") or [])
done.add(clip_id)
state["scheduled"] = sorted(done)
slot = when.strftime("%Y-%m-%d %H:%M")
slots = state.setdefault("used_slots", [])
if slot not in slots:
    slots.append(slot)
state["last"] = {"clip_id": clip_id, "when": slot + " PKT", "title": clip_id}
s.save_state(state)
print("scheduled", clip_id, slot)
