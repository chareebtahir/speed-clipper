import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
lines = []
for item in ui.controls(hwnd):
    name = (item.get("name") or "")
    low = name.lower()
    if any(k in low for k in ("scheduled", "got it", "close", "i can't", "public", "november", "save", "schedule")) and 100 < item.get("y", 0) < 950:
        lines.append(f"{item.get('type')} | {item.get('y')} | {name[:110]}")
print("\n".join(lines[:30]) or "none")
Path(r"D:\speed-clipper\output\sched_check.txt").write_text("\n".join(lines), encoding="utf-8")
