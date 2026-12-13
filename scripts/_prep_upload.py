"""Force-navigate Studio to upload page and report Select files."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ui.setup_log(ROOT)
    hwnd = studio()
    print("hwnd", hwnd, flush=True)
    for h, t, _c in ui._windows():
        if h == hwnd:
            print("title", t, flush=True)
    ui.focus(hwnd)
    dismiss_leave_site()
    url = ui.UPLOAD_URL
    print("goto", url, flush=True)
    ui.set_clipboard(url)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.3)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(url)
    time.sleep(0.2)
    ui._tap(ui.VK_RETURN)
    for i in range(30):
        time.sleep(1)
        dismiss_leave_site()
        hwnd = studio()
        ui.focus(hwnd)
        for h, t, _c in ui._windows():
            if h == hwnd:
                print(i, "title", t[:70], flush=True)
        try:
            items = ui.controls(hwnd)
        except Exception as exc:
            print(i, "controls err", exc, flush=True)
            continue
        keys = ("select files", "create", "upload", "add a title", "drag and drop")
        hits = []
        for it in items:
            n = (it.get("name") or "").lower()
            if any(k in n for k in keys) and 100 < it.get("y", 0) < 950:
                hits.append(
                    f"{it.get('type')} | {it.get('x')},{it.get('y')} | {it.get('name')}"
                )
        if hits:
            print(i, "hits:", flush=True)
            for h in hits[:12]:
                print(" ", h.encode("ascii", "replace").decode(), flush=True)
        btn = ui.find_control(items, "select files", type_name="Button")
        if btn:
            print("READY select files", btn, flush=True)
            return 0
        # try Create menu
        create = ui.find_control(items, "create", type_name="Button")
        if create and create.get("x", 0) > 1400 and 200 < create.get("y", 0) < 400 and i in {8, 16}:
            print("clicking Create", flush=True)
            ui.click(create["x"] + 20, create["y"] + create["h"] // 2)
            time.sleep(0.8)
            items = ui.controls(hwnd)
            up = ui.find_control(items, "upload videos") or ui.find_control(items, "upload video")
            if up:
                ui.click(up["x"] + 20, up["y"] + max(up["h"] // 2, 1))
                print("clicked Upload videos", flush=True)
    print("FAIL", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
