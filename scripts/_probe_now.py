import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

ui.setup_log(Path(__file__).resolve().parents[1])
hwnd = s.studio_hwnd()
print("hwnd", hwnd, flush=True)
if hwnd:
    ui.focus(hwnd)
    for h, t, _c in ui._windows():
        if h == hwnd:
            print("title", t.encode("ascii", "replace").decode(), flush=True)
    for it in ui.controls(hwnd):
        n = (it.get("name") or "").lower()
        if any(
            k in n
            for k in (
                "select files",
                "create",
                "upload",
                "got it",
                "close",
                "next",
                "schedule",
                "title",
                "draft",
                "add a title",
            )
        ):
            line = f"{it.get('type')} | {it.get('x')},{it.get('y')} | {it.get('name')}"
            print(line.encode("ascii", "replace").decode(), flush=True)
