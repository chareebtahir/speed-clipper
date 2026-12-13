"""Finish remaining SPLITPEAK settings: title lang + Basic info + About check."""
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
REPORT: list[str] = []


def log(msg: str) -> None:
    REPORT.append(msg)
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


scp.log = log  # type: ignore


def ensure_settings() -> list[dict]:
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    items = ui.controls(hwnd)
    if scp.find_in(items, "upload defaults") or scp.find_in(items, "general", type_name="MenuItem"):
        log("Settings dialog already open")
        return items
    return scp.open_settings()


def finish_title_lang() -> None:
    log("--- Title/description language ---")
    items = ensure_settings()
    ud = scp.find_in(items, "upload defaults")
    if ud:
        scp.click_item(ud)
        time.sleep(1.2)
    items = ui.controls(s.studio_hwnd())
    adv = scp.find_in(items, "advanced settings", type_name="TabItem") or scp.find_in(
        items, "advanced settings"
    )
    if adv:
        scp.click_item(adv)
        time.sleep(1.0)
    ok = scp.select_dropdown(
        ("title and description language select", "title and description language"),
        ("english (united states)", "english"),
    )
    log("Title/description language set" if ok else "Title/description language failed")
    scp.save_settings()
    scp.close_settings_if_open()


def finish_basic_info() -> None:
    log("--- Basic info ---")
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    scp.close_settings_if_open()
    time.sleep(0.5)
    items = ui.controls(hwnd)
    cust = scp.find_in(items, "customization", type_name="MenuItem")
    if cust:
        scp.click_item(cust)
        time.sleep(2.5)
    else:
        ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/editing/details")
        time.sleep(3.5)
    items = scp.dump("finish_custom")

    # Click Basic info tab — often first horizontal tab
    clicked = False
    for it in items:
        name = (it.get("name") or "").strip().lower()
        if name.startswith("basic info") or name == "basic info":
            scp.click_item(it)
            clicked = True
            time.sleep(2.0)
            break
    if not clicked:
        # Studio sometimes uses TabItem without 'info' visible; try URL hash
        ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/editing/details")
        time.sleep(3.0)
        items = ui.controls(hwnd)
        for it in items:
            n = (it.get("name") or "").lower()
            if "basic info" in n:
                scp.click_item(it)
                time.sleep(2.0)
                break

    items = scp.dump("finish_basic")
    box = scp.find_in(items, "tell viewers about your channel", type_name="Edit")
    if not box:
        # Scroll content area
        scp.wheel_at(900, 620, 5)
        time.sleep(0.5)
        items = ui.controls(hwnd)
        box = scp.find_in(items, "tell viewers about your channel", type_name="Edit")

    if box:
        scp.fill_edit(hwnd, box, DESCRIPTION)
        log("Channel About description filled")
        items = ui.controls(hwnd)
        pub = scp.find_in(items, "publish", type_name="Button")
        if pub and pub.get("y", 0) < 560:
            scp.click_item(pub)
            time.sleep(1.5)
            log("Published Basic info")
        else:
            log("Publish button not in expected zone")
    else:
        names = [
            f"{it.get('type')}:{it.get('name')}"
            for it in items
            if it.get("type") in {"Edit", "TabItem", "Button", "Text"}
            and 400 < it.get("y", 0) < 700
        ]
        log("Description edit not found. Mid-page controls sample:")
        for n in names[:25]:
            log("  " + n)


def verify_public_about() -> None:
    log("--- Verify public About ---")
    ui.open_url("https://www.youtube.com/@SplitpeakCuts/about")
    time.sleep(4.5)
    items = scp.dump("public_about")
    blob = " ".join((it.get("name") or "") for it in items).lower()
    for key in ("splitpeak", "shorts", "ducky", "ishowspeed", "pakistan", "reaction"):
        log(f"About mentions '{key}': {key in blob}")


def main() -> int:
    ui.setup_log(ROOT)
    finish_title_lang()
    finish_basic_info()
    verify_public_about()
    out = ROOT / "output" / "channel_settings_report2.txt"
    out.write_text("\n".join(REPORT), encoding="utf-8")
    main_rep = ROOT / "output" / "channel_settings_report.txt"
    prev = main_rep.read_text(encoding="utf-8") if main_rep.exists() else ""
    main_rep.write_text(prev + "\n\n" + "\n".join(REPORT), encoding="utf-8")
    log(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
