"""List on-screen Shorts rows so we can see the drafts that just uploaded."""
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
    if item.get("y", 0) < 200 or item.get("y", 0) > 980:
        continue
    if any(key in low for key in ("clip", "draft", "upload", "edit draft", "video thumbnail", "scheduled")):
        lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {name[:150]}")
out = Path(__file__).resolve().parents[1] / "output" / "new_rows.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print(f"{len(lines)} rows")
