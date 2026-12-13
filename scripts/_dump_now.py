import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

ROOT = Path(__file__).resolve().parents[1]
ui.setup_log(ROOT)
hwnd = s.studio_hwnd()
print("hwnd", hwnd, flush=True)
if hwnd:
    ui.focus(hwnd)
time.sleep(0.5)
items = ui.controls(hwnd) if hwnd else []
lines = [
    f"{it.get('type')} | {it.get('x')},{it.get('y')} | {it.get('name')}"
    for it in items
    if it.get("y", 0) > 100
]
(ROOT / "output" / "_now_ui.txt").write_text("\n".join(lines), encoding="utf-8")
for it in items:
    n = (it.get("name") or "").lower()
    if any(k in n for k in ("setting", "upload", "save", "close", "general", "basic info", "branding")):
        print(
            f"{it.get('type')} | {it.get('x')},{it.get('y')} | {it.get('name')}".encode(
                "ascii", "replace"
            ).decode(),
            flush=True,
        )
print("total", len(lines), flush=True)
