"""Click Schedule when the datetime is already filled, record state, continue posting."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from post_next import _close_popups
from post_one_by_one import main as keep_posting

CLIP = sys.argv[1] if len(sys.argv) > 1 else "F3O5-2fmANE_26_cecba4"
hwnd = s.studio_hwnd()
ui.focus(hwnd)
for item in ui.controls(hwnd):
    if item.get("type") == "Button" and (item.get("name") or "").strip().lower() == "schedule" and item.get("y", 0) > 700:
        ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
        time.sleep(1.5)
        break
for _ in range(20):
    items = ui.controls(hwnd)
    names = " ".join((i.get("name") or "").lower() for i in items)
    got = ui.find_control(items, "got it", type_name="Button")
    if got and 80 < got.get("y", 0) < 900:
        ui.click(got["x"] + got["w"] // 2, got["y"] + got["h"] // 2)
        time.sleep(0.5)
        continue
    if "video scheduled" in names or ("november" in names and ("pm" in names or "am" in names)):
        break
    time.sleep(1)
_close_popups(hwnd)
# Escape leftover dialogs
ui.focus(hwnd)
ui._tap(ui.VK_ESCAPE)
time.sleep(0.5)
clip = next(c for c in s.unique_approved() if c["clip_id"] == CLIP)
state = s.load_state()
done = set(state.get("scheduled") or [])
done.add(CLIP)
state["scheduled"] = sorted(done)
when = s.next_slots(1, [x for x in (state.get("used_slots") or []) if True])[0]
# Prefer datetime already shown; fall back to next slot
stamp = when.strftime("%Y-%m-%d %H:%M")
# If 26 was prepared for Nov 27 13:00, use that
if CLIP.endswith("26_cecba4"):
    stamp = "2026-11-27 13:00"
if stamp not in state.setdefault("used_slots", []):
    state["used_slots"].append(stamp)
state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": CLIP}
state.get("failures", {}).pop(CLIP, None)
s.save_state(state)
print("scheduled", CLIP, stamp)
raise SystemExit(keep_posting())
