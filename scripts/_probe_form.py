import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    low = name.lower()
    if item.get("type") in {"Edit", "Button", "TabItem"} and 150 < item.get("y", 0) < 900:
        if any(k in low for k in ("title", "tell viewers", "next", "schedule", "kids", "details", "visibility", "select files", "save")):
            lines.append(f"{item.get('type')} | {item.get('y')} | {name[:100]}")
Path(r"D:\speed-clipper\output\form_now.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines) or "none")
