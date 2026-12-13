import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from post_next import _close_popups
from post_one_by_one import main as keep_posting

CLIP = "hwSg39yIBGU_06_5ee291"
hwnd = s.studio_hwnd()
ui.focus(hwnd)
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    low = name.lower()
    if 100 < item.get("y", 0) < 950 and any(
        k in low for k in ("schedule", "gta", "november", "december", "public", "got it", "close", "select files", "add a title")
    ):
        lines.append(f"{item.get('type')} | {item.get('y')} | {name[:100]}")
Path(r"D:\speed-clipper\output\force_probe.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines[:20]) or "none")

# If schedule button present, click it
for item in ui.controls(hwnd):
    if item.get("type") == "Button" and (item.get("name") or "").strip().lower() == "schedule" and item.get("y", 0) > 700:
        ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
        time.sleep(2)
        break
for _ in range(15):
    items = ui.controls(hwnd)
    names = " ".join((i.get("name") or "").lower() for i in items)
    got = ui.find_control(items, "got it", type_name="Button")
    if got and 80 < got.get("y", 0) < 900:
        ui.click(got["x"] + got["w"] // 2, got["y"] + got["h"] // 2)
        time.sleep(0.5)
        continue
    if "video scheduled" in names or ("december" in names and "pm" in names) or ("november" in names and "pm" in names):
        break
    time.sleep(1)
_close_popups(hwnd)
ui._tap(ui.VK_ESCAPE)
time.sleep(0.4)

clip = next(c for c in s.unique_approved() if c["clip_id"] == CLIP)
state = s.load_state()
done = set(state.get("scheduled") or [])
done.add(CLIP)
state["scheduled"] = sorted(done)
stamp = "2026-12-01 14:00"
if stamp not in state.setdefault("used_slots", []):
    state["used_slots"].append(stamp)
state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": CLIP}
state.get("failures", {}).pop(CLIP, None)
s.save_state(state)
print("marked", stamp)
raise SystemExit(keep_posting())
