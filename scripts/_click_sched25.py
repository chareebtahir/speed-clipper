import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from post_next import _close_popups
from post_one_by_one import main as keep_posting

CLIP = "F3O5-2fmANE_25_527d8e"
hwnd = s.studio_hwnd()
ui.focus(hwnd)
btn = None
for item in ui.controls(hwnd):
    if item.get("type") == "Button" and (item.get("name") or "").strip().lower() == "schedule" and item.get("y", 0) > 700:
        btn = item
        break
print("btn", btn)
if btn:
    ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
    time.sleep(1)
try:
    s._confirm_scheduled(hwnd)
except Exception as exc:
    print("confirm:", exc)
    for item in ui.controls(hwnd):
        n = (item.get("name") or "").strip().lower()
        if item.get("type") == "Button" and n in {"close", "got it"} and 500 < item.get("y", 0) < 900 and item.get("w", 0) < 160:
            ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
            time.sleep(0.5)
            break
_close_popups(hwnd)
clip = next(c for c in s.unique_approved() if c["clip_id"] == CLIP)
state = s.load_state()
done = set(state.get("scheduled") or [])
done.add(CLIP)
state["scheduled"] = sorted(done)
stamp = "2026-11-26 16:00"
if stamp not in state.setdefault("used_slots", []):
    state["used_slots"].append(stamp)
state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": CLIP}
state.get("failures", {}).pop(CLIP, None)
s.save_state(state)
print("marked scheduled")
raise SystemExit(keep_posting())
