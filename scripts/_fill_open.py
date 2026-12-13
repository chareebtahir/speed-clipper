"""Fill the upload dialog that is already open, using the clip number in its header."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
index = ""
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip()
    if item.get("type") == "Text" and name.lower().startswith("clip ") and item.get("y", 0) < 420:
        index = name.split()[-1].zfill(2)
        break
if not index:
    raise SystemExit("no clip header")
clip = next(item for item in s.unique_approved() if item["clip_id"].startswith(f"F3O5-2fmANE_{index}_"))
print(f"filling {clip['clip_id']} | {clip['title']}", flush=True)
s._fill_details(hwnd, clip)
print("filled", flush=True)
