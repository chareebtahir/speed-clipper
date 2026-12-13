import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
expand = None
for item in ui.controls(hwnd):
    if item.get("type") == "Button" and (item.get("name") or "").lower() == "click to expand":
        if 200 < item.get("y", 0) < 850:
            expand = item
            break
print("expand", expand)
if not expand:
    raise SystemExit(1)
ui.click(expand["x"] + expand["w"] // 2, expand["y"] + expand["h"] // 2)
time.sleep(0.7)
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    if item.get("type") in {"Button", "Edit"} and 300 < item.get("y", 0) < 900:
        if any(key in name.lower() for key in ("nov", "dec", "202", "pm", "am", "schedule", "expand")) or name[:3] in {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"}:
            lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {name}")
print("\n".join(lines) or "no date")
