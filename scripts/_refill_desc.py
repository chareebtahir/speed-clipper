"""Force-fill and publish full SPLITPEAK channel description."""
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
    hwnd = s.studio_hwnd()
    if hwnd:
        ui.focus(hwnd)
        ui._tap(ui.VK_ESCAPE)
        time.sleep(0.5)

    ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/editing/details")
    time.sleep(4.5)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    items = ui.controls(hwnd)

    for it in items:
        n = (it.get("name") or "").strip().lower()
        if "basic info" in n and it.get("x", 0) < 1000 and 450 < it.get("y", 0) < 620:
            scp.click_item(it)
            log("Clicked Basic info")
            time.sleep(2.0)
            break

    box = None
    for _ in range(12):
        items = ui.controls(hwnd)
        box = scp.find_in(items, "tell viewers about your channel", type_name="Edit")
        if box and 260 < box.get("y", 0) < 800:
            break
        scp.wheel_at(950, 620, -5)
        time.sleep(0.3)
    if not box:
        box = scp.find_in(ui.controls(hwnd), "tell viewers about your channel", type_name="Edit")
    if not box:
        log("FAIL no description edit")
        scp.dump("refill_fail")
        return 1

    log(f"Filling description at y={box.get('y')} len={len(DESCRIPTION)}")
    scp.fill_edit(hwnd, box, DESCRIPTION)
    time.sleep(0.8)

    # Publish — may be near top
    for _ in range(6):
        items = ui.controls(hwnd)
        pub = scp.find_in(items, "publish", type_name="Button")
        if pub and 200 < pub.get("y", 0) < 560 and pub.get("x", 0) > 1500:
            scp.click_item(pub)
            time.sleep(2.0)
            log("Published")
            break
        scp.wheel_at(950, 500, 4)
        time.sleep(0.3)
    else:
        log("Publish button not clicked")

    scp.dump("refill_done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
