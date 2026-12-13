import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

hwnd = studio()
items = ui.controls(hwnd)
keys = (
    "schedule", "publish", "public", "private", "unlisted", "title", "select",
    "upload", "expand", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug",
    "sep", "oct", "nov", "dec", "pm", "am", "2025", "2026", "leave", "cancel",
    "done", "next", "save", "draft", "checks", "visibility",
)
for it in items:
    n = (it.get("name") or "")[:80]
    t = it.get("type")
    y = it.get("y", 0)
    low = n.lower()
    if any(k in low for k in keys) or t in ("Edit", "RadioButton"):
        print(f"{t:12} y={y:4} {n}")
print("---")
print("total", len(items))
for h, t, c in ui._windows():
    if h == hwnd:
        print("title", t[:100])
        break
