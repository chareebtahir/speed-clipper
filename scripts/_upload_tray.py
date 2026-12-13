import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

hwnd = None
for handle, title, _cls in ui._windows():
    if "YouTube Studio" in title and "Google Chrome" in title:
        hwnd = handle
        break
ui.focus(hwnd)
items = ui.controls(hwnd)
lines = []
for item in items:
    name = item.get("name") or ""
    low = name.lower()
    if any(key in low for key in ("upload", "clip_", "pencil", "edit", "draft", "title", "processing")):
        lines.append(
            f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {name}"
        )
out = Path(__file__).resolve().parents[1] / "output" / "tray.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print(f"lines {len(lines)}")
