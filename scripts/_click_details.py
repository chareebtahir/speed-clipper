import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

hwnd = None
for handle, title, _cls in ui._windows():
    if "YouTube Studio" in title and "Google Chrome" in title:
        hwnd = handle
        break
ui.focus(hwnd)
time.sleep(0.3)
ui.click(758, 427)
time.sleep(1.2)
items = ui.controls(hwnd)
lines = []
for item in items:
    name = (item.get("name") or "").lower()
    if item.get("type") in {"Edit", "TabItem", "RadioButton"} or any(
        key in name for key in ("title", "description", "tell viewers", "kids", "show more", "tag")
    ):
        lines.append(
            f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {item.get('name')}"
        )
out = Path(__file__).resolve().parents[1] / "output" / "details_probe.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print(f"lines {len(lines)}")
