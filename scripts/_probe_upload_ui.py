"""See what Studio shows right now (drafts / details / picker)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ui.setup_log(ROOT)
    hwnd = s.studio_hwnd()
    print("hwnd", hwnd, flush=True)
    if not hwnd:
        return 1
    ui.focus(hwnd)
    items = ui.controls(hwnd)
    keys = (
        "select files",
        "add a title",
        "tell viewers",
        "next",
        "schedule",
        "draft",
        "upload",
        "save",
        "close",
        "no thanks",
        "edit",
        "checks",
    )
    for it in items:
        n = (it.get("name") or "").lower()
        if any(k in n for k in keys) or it.get("type") == "Edit":
            line = f"{it.get('type')} | {it.get('x')},{it.get('y')} | {it.get('name')}"
            print(line.encode("ascii", "replace").decode(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
