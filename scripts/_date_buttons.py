import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
lines = []
for item in ui.controls(hwnd):
    if 250 < item.get("y", 0) < 900 and item.get("type") in {"Button", "Edit", "Text", "RadioButton"}:
        name = item.get("name") or ""
        if any(key in name.lower() for key in ("nov", "dec", "2026", "schedule", "pm", "am", "expand", "public", "date", "time")):
            lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {name}")
out = Path(__file__).resolve().parents[1] / "output" / "date_buttons.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines) or "none")
