import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields
from post_next import _close_popups

CLIP = "F3O5-2fmANE_26_cecba4"
hwnd = s.studio_hwnd()
ui.focus(hwnd)
items = ui.controls(hwnd)
lines = []
for item in items:
    name = item.get("name") or ""
    if 150 < item.get("y", 0) < 900 and item.get("type") in {"Edit", "Button", "Text", "TabItem"}:
        if any(k in name.lower() for k in ("title", "tell viewers", "schedule", "lay down", "ducky", "details", "next", "november")):
            lines.append(f"{item.get('type')} | {item.get('y')} | {name[:100]}")
Path(r"D:\speed-clipper\output\unstick26.txt").write_text("\n".join(lines), encoding="utf-8")
print(len(lines))

clip = next(c for c in s.unique_approved() if c["clip_id"] == CLIP)
# If details still open, fill; if already on visibility, just schedule.
title = ui.find_control(items, "add a title", type_name="Edit")
if title and 150 < title.get("y", 0) < 800:
    _type_fields(hwnd, clip)
    _advance(hwnd)
else:
    # go Details if needed then fill
    det = ui.find_control(items, "details", type_name="TabItem")
    if det:
        ui.click(det["x"] + det["w"] // 2, det["y"] + det["h"] // 2)
        time.sleep(1)
        if ui.find_control(ui.controls(hwnd), "add a title", type_name="Edit"):
            _type_fields(hwnd, clip)
            _advance(hwnd)
state = s.load_state()
when = s.next_slots(1, state.get("used_slots") or [])[0]
_schedule(hwnd, when)
_close_popups(hwnd)
done = set(state.get("scheduled") or [])
done.add(CLIP)
state["scheduled"] = sorted(done)
stamp = when.strftime("%Y-%m-%d %H:%M")
if stamp not in state.setdefault("used_slots", []):
    state["used_slots"].append(stamp)
state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": CLIP}
s.save_state(state)
print("done", stamp)
