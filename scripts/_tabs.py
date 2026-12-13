import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
lines = []
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip().lower()
    if "short" in name and item.get("type") in {"TabItem", "Button", "Text", "Hyperlink"}:
        lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {item.get('name')}")
out = Path(__file__).resolve().parents[1] / "output" / "tabs.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines) or "none")
