"""Re-open Basic info and verify description field contains full SEO text."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _seo_channel import DESCRIPTION
import setup_channel_pro as scp

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = "UChCQlZueYWjrFKhm4Oetqdw"


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def main() -> int:
    ui.setup_log(ROOT)
    # ensure settings closed
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.5)

    ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/editing/details")
    time.sleep(4.0)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    items = ui.controls(hwnd)

    for it in items:
        n = (it.get("name") or "").strip().lower()
        if n.startswith("basic info") and it.get("x", 0) < 1000 and 450 < it.get("y", 0) < 600:
            scp.click_item(it)
            time.sleep(2.0)
            break

    # scroll description into view
    for _ in range(10):
        items = ui.controls(hwnd)
        box = scp.find_in(items, "tell viewers about your channel", type_name="Edit")
        if box and 280 < box.get("y", 0) < 780:
            break
        scp.wheel_at(900, 620, -4)
        time.sleep(0.35)
    else:
        box = scp.find_in(ui.controls(hwnd), "tell viewers about your channel", type_name="Edit")

    if not box:
        log("No description box")
        return 1

    # Click and select-all copy to read current value
    ui.click(box["x"] + 40, box["y"] + 20)
    time.sleep(0.3)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, 0x43)  # C
    time.sleep(0.4)
    # read clipboard via PowerShell-less: use ctypes OpenClipboard
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    CF_UNICODETEXT = 13
    user32.OpenClipboard(0)
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        data = ctypes.c_wchar_p(handle).value or ""
    finally:
        user32.CloseClipboard()

    log(f"Description length: {len(data)}")
    log(f"Starts: {data[:120]!r}")
    for key in ("Ducky", "Pakistan", "reaction", "IShowSpeed", "captions", "1:00"):
        log(f"contains {key}: {key in data}")

    if "Ducky" not in data or "Pakistan" not in data:
        log("Re-filling full DESCRIPTION and publishing")
        # Scroll into view again
        scp.fill_edit(hwnd, box, DESCRIPTION)
        time.sleep(0.5)
        items = ui.controls(hwnd)
        pub = scp.find_in(items, "publish", type_name="Button")
        if pub and pub.get("y", 0) < 560:
            scp.click_item(pub)
            time.sleep(2.0)
            log("Re-published")
        else:
            # Publish may need scroll to top
            scp.wheel_at(900, 500, 8)
            time.sleep(0.5)
            pub = scp.find_in(ui.controls(hwnd), "publish", type_name="Button")
            if pub:
                scp.click_item(pub)
                time.sleep(2.0)
                log("Re-published after scroll")
            else:
                log("Publish not found")
    else:
        log("Full description already present in Studio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
