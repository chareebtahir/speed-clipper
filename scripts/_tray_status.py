import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
if not hwnd:
    for handle, title, _cls in ui._windows():
        if "Chrome" in title and ("Studio" in title or "YouTube" in title):
            hwnd = handle
            break
print("hwnd", hwnd)
ui.focus(hwnd)
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    low = name.lower()
    if any(k in low for k in ("upload", "clip_", "select files", "draft", "processing", "edit video")):
        lines.append(f"{item.get('type')} | {item.get('y')} | {name[:120]}")
print("\n".join(lines[:40]) or "no tray")
Path(r"D:\speed-clipper\output\tray_status.txt").write_text("\n".join(lines), encoding="utf-8")
