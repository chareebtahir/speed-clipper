"""Wait until the five-file tray finishes, then open the first video's editor."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

deadline = time.time() + 180
hwnd = None
last = ""
while time.time() < deadline:
    for handle, title, _cls in ui._windows():
        if "YouTube Studio" in title and "Google Chrome" in title:
            hwnd = handle
            break
    items = ui.controls(hwnd)
    names = [item.get("name") or "" for item in items]
    header = next((name for name in names if name.lower().startswith("uploading")), "")
    ready = [name for name in names if name.startswith("clip_") and "100%" in name]
    last = f"{header} | ready {len(ready)}"
    print(last, flush=True)
    if len(ready) >= 5 or (header and "5 of 5" in header and "100%" in " ".join(names)):
        break
    if not header and any(name.startswith("Edit video clip_") for name in names):
        break
    time.sleep(4)

edit = None
for item in ui.controls(hwnd):
    if (item.get("name") or "").startswith("Edit video clip_04"):
        edit = item
        break
print("edit", edit, flush=True)
if edit:
    ui.focus(hwnd)
    ui.click(edit["x"] + 30, edit["y"] + edit["h"] // 2)
    time.sleep(2.5)
print("opened")
