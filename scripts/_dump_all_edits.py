import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _upload_one_now import studio
from _finish_drafts import _wheel

ui.setup_log(Path(__file__).resolve().parents[1])
hwnd = studio()
ui.focus(hwnd)
items = ui.controls(hwnd)
edits = [it for it in items if it.get("type") == "Edit"]
print(f"edits={len(edits)}", flush=True)
for it in edits:
    print(
        f"{it.get('x')},{it.get('y')} {it.get('w')}x{it.get('h')} | {(it.get('name') or '')[:100]}".encode(
            "ascii", "replace"
        ).decode(),
        flush=True,
    )
print("--- scroll ---", flush=True)
for _ in range(8):
    _wheel(-3)
    time_module = __import__("time")
    time_module.sleep(0.3)
items = ui.controls(hwnd)
edits = [it for it in items if it.get("type") == "Edit"]
print(f"edits after scroll={len(edits)}", flush=True)
for it in edits:
    print(
        f"{it.get('x')},{it.get('y')} {it.get('w')}x{it.get('h')} | {(it.get('name') or '')[:100]}".encode(
            "ascii", "replace"
        ).decode(),
        flush=True,
    )
