"""Open one visible draft, write the title and description, and stop so they can be checked."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _type_fields

label = sys.argv[1].lower()
hwnd = s.studio_hwnd()
ui.focus(hwnd)
row = None
for item in ui.controls(hwnd):
    name = (item.get("name") or "").lower()
    if name.startswith("video thumbnail:") and label in name and 450 < item.get("y", 0) < 750:
        row = item
        break
print("row", row)
if not row:
    raise SystemExit(1)
edit = None
for item in ui.controls(hwnd):
    if (item.get("name") or "").lower() == "edit draft" and abs(item.get("y", 0) - row["y"]) < 40:
        edit = item
        break
print("edit", edit)
if not edit:
    raise SystemExit(2)
ui.click(edit["x"] + 50, edit["y"] + 36)
time.sleep(1.8)
clip = next(
    item
    for item in s.unique_approved()
    if item["clip_id"].startswith("F3O5-2fmANE_") and item["index"] == label.split()[-1].zfill(2)
)
print("using", clip["title"], flush=True)
_type_fields(hwnd, clip)
print("checked")
