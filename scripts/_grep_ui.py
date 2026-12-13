import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
needle = sys.argv[1].lower()
lines = []
for item in ui.controls(hwnd):
    name = item.get("name") or ""
    if needle in name.lower():
        lines.append(f"{item.get('type')} | {item.get('x')},{item.get('y')} | {name[:160]}")
out = Path(__file__).resolve().parents[1] / "output" / "grep_ui.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print(f"{len(lines)} hits")
