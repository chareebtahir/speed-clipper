import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

hwnd = None
for handle, title, _cls in ui._windows():
    if "YouTube Studio" in title and "Google Chrome" in title:
        hwnd = handle
        break
out = Path(__file__).resolve().parents[1] / "output" / "studio_probe.txt"
if not hwnd:
    out.write_text("NO STUDIO", encoding="utf-8")
    raise SystemExit(1)
ui.focus(hwnd)
items = ui.controls(hwnd)
lines = [
    f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {item.get('name')}"
    for item in items
]
out.write_text("\n".join(lines), encoding="utf-8")
print(f"wrote {len(lines)} from {hwnd}")
