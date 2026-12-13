import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from post_next import SHORTS_URL, _close_popups

ui.open_url(SHORTS_URL)
time.sleep(3)
hwnd = s.studio_hwnd()
ui.focus(hwnd)
_close_popups(hwnd)
time.sleep(1)
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    low = name.lower()
    if any(k in low for k in ("clip", "draft", "edit", "filter", "thumbnail", "ducky", "scheduled")) and 200 < item.get("y", 0) < 950:
        lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} | {name[:140]}")
out = Path(r"D:\speed-clipper\output\shorts_probe.txt")
out.write_text("\n".join(lines), encoding="utf-8")
print(f"{len(lines)} lines")
print("\n".join(lines[:30]))
