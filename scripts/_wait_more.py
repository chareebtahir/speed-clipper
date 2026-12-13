import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

stems = ["clip_09", "clip_10", "clip_11", "clip_12", "clip_13"]
hwnd = s.studio_hwnd()
deadline = time.time() + 180
last = ""
while time.time() < deadline:
    names = [(item.get("name") or "").lower() for item in ui.controls(hwnd)]
    blob = " | ".join(names)
    ready = sum(1 for stem in stems if any(stem in name and "100%" in name for name in names))
    header = next((name for name in names if name.startswith("upload")), "")
    last = f"{header} ready {ready}"
    print(last, flush=True)
    if "uploads complete" in blob or ready >= 5:
        break
    time.sleep(5)
print("final", last)
