import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

hwnd = None
for handle, title, _cls in ui._windows():
    if "YouTube Studio" in title and "Google Chrome" in title:
        hwnd = handle
        break
items = ui.controls(hwnd)
lines = []
for item in items:
    name = item.get("name") or ""
    if item.get("y", 0) < 0 or item.get("y", 0) > 1000:
        continue
    if item.get("type") in {"Edit", "Button", "RadioButton", "ListItem", "TabItem"} or any(
        key in name.lower() for key in ("clip", "title", "description", "tag", "kids", "show", "next", "schedule")
    ):
        lines.append(
            f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {name}"
        )
out = Path(__file__).resolve().parents[1] / "output" / "dialog_fields.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print(len(lines))
