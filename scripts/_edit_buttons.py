import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    if "edit draft" in name.lower() or name.lower().startswith("clip ") or name.lower().startswith("what was"):
        if 300 < item.get("y", 0) < 950:
            lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} {item.get('w')}x{item.get('h')} | {name[:100]}")
out = Path(__file__).resolve().parents[1] / "output" / "edit_buttons.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
