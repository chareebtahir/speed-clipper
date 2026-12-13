import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
# try filter
filt = None
for item in ui.controls(hwnd):
    if item.get("type") == "Edit" and (item.get("name") or "").lower() == "filter":
        filt = item
        break
print("filter", filt)
if filt:
    ui.fill_control(hwnd, filt, "clip 25")
    time.sleep(2)
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    if 200 < item.get("y", 0) < 950 and any(
        k in name.lower() for k in ("clip", "draft", "edit", "no results", "thumbnail", "ducky", "i can't")
    ):
        lines.append(f"{item.get('type')} | {item.get('y')} | {name[:140]}")
print("\n".join(lines) or "empty")
# clear and try Videos tab
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip().lower()
    if item.get("type") == "TabItem" and name.startswith("videos") and 300 < item.get("y", 0) < 520:
        ui.click(item["x"] + 20, item["y"] + 20)
        time.sleep(2)
        break
if filt:
    filt = ui.find_control(ui.controls(hwnd), "filter", type_name="Edit")
    if filt:
        ui.fill_control(hwnd, filt, "clip 25")
        time.sleep(2)
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    if 200 < item.get("y", 0) < 950 and any(k in name.lower() for k in ("clip", "draft", "edit", "no results", "thumbnail")):
        lines.append(f"{item.get('type')} | {item.get('y')} | {name[:140]}")
print("VIDEOS", "\n".join(lines) or "empty")
Path(r"D:\speed-clipper\output\clip25_find.txt").write_text("\n".join(lines), encoding="utf-8")
