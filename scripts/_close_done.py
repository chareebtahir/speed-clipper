import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

CLIP_ID = "F3O5-2fmANE_03_57701c"
hwnd = s.studio_hwnd()
ui.focus(hwnd)
ui.click(1435, 743)
time.sleep(1.0)
state = s.load_state()
done = set(state.get("scheduled") or [])
done.add(CLIP_ID)
state["scheduled"] = sorted(done)
slots = state.setdefault("used_slots", [])
if "2026-11-21 15:00" not in slots:
    slots.append("2026-11-21 15:00")
state["last"] = {
    "title": "BHAI DEKHO YE 03",
    "when": "2026-11-21 15:00 PKT",
    "clip_id": CLIP_ID,
    "note": "scheduled before the title fix; title still needs an edit",
}
state.get("failures", {}).pop(CLIP_ID, None)
s.save_state(state)
print("closed and recorded", CLIP_ID)
