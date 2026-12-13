"""Close Settings modal, open Customization Basic info, publish About description."""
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


def force_close_settings() -> None:
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    for _ in range(4):
        items = ui.controls(hwnd)
        if not (
            scp.find_in(items, "upload defaults")
            or scp.find_in(items, "general", type_name="MenuItem")
        ):
            log("Settings closed")
            return
        close = None
        for it in items:
            if (it.get("name") or "").lower() == "close" and it.get("type") == "Button":
                if it.get("x", 0) > 1500 and it.get("y", 0) > 800:
                    close = it
                    break
        if close:
            scp.click_item(close)
            time.sleep(1.0)
        else:
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.6)
    log("Settings may still be open")


def main() -> int:
    ui.setup_log(ROOT)
    force_close_settings()

    # Customization via left nav
    hwnd = s.studio_hwnd()
    items = ui.controls(hwnd)
    cust = scp.find_in(items, "customization", type_name="MenuItem")
    if cust:
        scp.click_item(cust)
        time.sleep(2.5)
    else:
        ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/editing/details")
        time.sleep(3.5)

    items = scp.dump("basic_nav")
    # Horizontal tabs under Channel customization: Basic info / Branding / Layout
    for it in items:
        name = (it.get("name") or "").strip().lower()
        typ = it.get("type") or ""
        if "basic info" in name and typ in {"TabItem", "Button", "Text", "Hyperlink", "ListItem"}:
            # Prefer content tabs (y ~500), not Settings modal tabs
            if 480 < it.get("y", 0) < 580 and it.get("x", 0) < 1200:
                scp.click_item(it)
                log(f"Clicked customization Basic info tab at {it}")
                time.sleep(2.0)
                break
    else:
        # Try any Basic info not inside settings x range of modal tabs at 1023
        for it in items:
            if "basic info" in (it.get("name") or "").lower() and it.get("x", 0) < 1000:
                scp.click_item(it)
                log(f"Clicked Basic info fallback {it}")
                time.sleep(2.0)
                break

    items = scp.dump("basic_form")
    box = scp.find_in(items, "tell viewers about your channel", type_name="Edit")
    if not box:
        scp.wheel_at(900, 650, 6)
        time.sleep(0.5)
        items = ui.controls(hwnd)
        box = scp.find_in(items, "tell viewers about your channel", type_name="Edit")
    if not box:
        # list edits
        edits = [it for it in items if it.get("type") == "Edit" and it.get("y", 0) > 400]
        log(f"Edits found: {len(edits)}")
        for e in edits[:10]:
            log(f"  {e}")
        # Sometimes description placeholder differs
        box = scp.find_in(items, "tell viewers", type_name="Edit")

    if not box:
        log("FAIL: no channel description box")
        return 1

    scp.fill_edit(hwnd, box, DESCRIPTION)
    log("Filled channel description")
    time.sleep(0.5)
    items = ui.controls(hwnd)
    pub = scp.find_in(items, "publish", type_name="Button")
    if pub:
        scp.click_item(pub)
        time.sleep(2.0)
        log("Published")
    else:
        log("No Publish button")

    # Verify About
    ui.open_url("https://www.youtube.com/@SplitpeakCuts/about")
    time.sleep(4.5)
    items = scp.dump("public_about2")
    blob = " ".join((it.get("name") or "") for it in items).lower()
    for key in ("splitpeak", "ducky", "ishowspeed", "pakistan", "reaction", "shorts", "captions"):
        log(f"About '{key}': {key in blob}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
