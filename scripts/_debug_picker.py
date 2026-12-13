"""Click Select files and dump every top-level window until Open appears."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _batch_remaining import dismiss_strays, ensure_studio

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ui.setup_log(ROOT)
    dismiss_strays()
    hwnd = ensure_studio()
    ui.focus(hwnd)
    btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
    if not btn:
        ui.goto(hwnd, ui.UPLOAD_URL)
        time.sleep(3)
        hwnd = ensure_studio()
        btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
    print("btn", btn, flush=True)
    if not btn:
        return 1
    ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
    for i in range(30):
        print(f"--- {i} ---", flush=True)
        for h, t, c in ui._windows():
            print(f"{h} | {c} | {t[:80]}".encode("ascii", "replace").decode(), flush=True)
        d = ui.file_dialog()
        m = ui._modern_explorer_picker()
        print("file_dialog", d, "modern", m, flush=True)
        if d or m:
            return 0
        time.sleep(0.5)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
