import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _upload_one_now import studio
from _finish_drafts import _wheel

ui.setup_log(Path(__file__).resolve().parents[1])
hwnd = studio()
ui.focus(hwnd)
for pass_i in range(3):
    print(f"=== pass {pass_i} ===", flush=True)
    for it in ui.controls(hwnd):
        if it.get("type") in {"Edit", "Button", "Text", "RadioButton"} and 280 < it.get("y", 0) < 920:
            line = f"{it.get('type')} | {it.get('x')},{it.get('y')} | {(it.get('name') or '')[:80]}"
            print(line.encode("ascii", "replace").decode(), flush=True)
    _wheel(-3)
