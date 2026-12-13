"""Type this clip's title and description into the open details dialog. No scrolling."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

index = sys.argv[1]
hwnd = s.studio_hwnd()
ui.focus(hwnd)
clip = next(item for item in s.unique_approved() if item["clip_id"].startswith(f"F3O5-2fmANE_{index}_"))
items = ui.controls(hwnd)
title = ui.find_control(items, "add a title", type_name="Edit")
desc = ui.find_control(items, "tell viewers about your video", type_name="Edit")
print("title", title)
print("desc", desc)
if not title or not desc:
    raise SystemExit(1)
if not (200 < title["y"] < 800 and 200 < desc["y"] < 900):
    raise SystemExit("fields are off screen")
ui.fill_control(hwnd, title, clip["title"][:100])
time.sleep(0.3)
ui.fill_control(hwnd, desc, clip["description"][:4900])
time.sleep(0.3)
print("typed", clip["title"])
