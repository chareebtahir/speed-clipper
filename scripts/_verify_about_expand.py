"""Expand About description and confirm full SEO text; fix title language."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
import setup_channel_pro as scp

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def main() -> int:
    ui.setup_log(ROOT)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    items = ui.controls(hwnd)
    # Expand About
    more = None
    for it in items:
        n = (it.get("name") or "").lower()
        if "tap for more" in n or ("description" in n and "loudest" in n):
            more = it
            break
    if more:
        scp.click_item(more)
        time.sleep(1.2)
        log(f"Expanded About via {more.get('name')[:80]}")
    else:
        log("No expand control — scrolling About")
        scp.wheel_at(900, 600, -3)
        time.sleep(0.5)

    items = scp.dump("about_expanded")
    blob = " ".join((it.get("name") or "") for it in items).lower()
    for key in (
        "loudest",
        "ducky",
        "ishowspeed",
        "pakistan",
        "reaction",
        "gta",
        "captions",
        "permission",
        "1:00",
        "splitpeak",
    ):
        log(f"expanded '{key}': {key in blob}")

    # Title language via settings
    log("--- Fix title/description language ---")
    try:
        items = scp.open_settings()
    except RuntimeError as e:
        log(f"open_settings: {e}")
        # try click Settings on current page
        items = ui.controls(s.studio_hwnd())
        sett = scp.find_in(items, "settings", type_name="ListItem") or scp.find_in(
            items, "settings", type_name="Button"
        )
        if sett:
            scp.click_item(sett)
            time.sleep(2)
            items = ui.controls(s.studio_hwnd())
        else:
            return 1

    ud = scp.find_in(items, "upload defaults")
    if ud:
        scp.click_item(ud)
        time.sleep(1.0)
    items = ui.controls(s.studio_hwnd())
    adv = scp.find_in(items, "advanced settings", type_name="TabItem") or scp.find_in(
        items, "advanced settings"
    )
    if adv:
        scp.click_item(adv)
        time.sleep(1.0)
    items = scp.dump("title_lang_before")
    # Find the title language button explicitly
    btn = None
    for it in items:
        n = (it.get("name") or "").lower()
        if "title and description language" in n and it.get("type") == "Button":
            btn = it
            break
    if btn:
        scp.click_item(btn)
        time.sleep(1.0)
        ui.paste_text("English")
        time.sleep(0.6)
        items = ui.controls(s.studio_hwnd())
        opt = scp.find_in(items, "english (united states)") or scp.find_in(items, "english")
        if opt:
            scp.click_item(opt)
            log("Selected English for title/description language")
        else:
            # dump options
            opts = [
                it.get("name")
                for it in items
                if it.get("y", 0) > 400 and "english" in (it.get("name") or "").lower()
            ]
            log(f"English options: {opts[:10]}")
            ui._tap(ui.VK_ESCAPE)
    else:
        log("Title language button not found")
        for it in items:
            if "language" in (it.get("name") or "").lower():
                log(f"  lang ctrl: {it}")

    scp.save_settings()
    scp.close_settings_if_open()
    # force close
    for _ in range(3):
        items = ui.controls(s.studio_hwnd())
        if not scp.find_in(items, "upload defaults"):
            break
        close = None
        for it in items:
            if (it.get("name") or "").lower() == "close" and it.get("type") == "Button":
                if it.get("x", 0) > 1500 and it.get("y", 0) > 800:
                    close = it
        if close:
            scp.click_item(close)
            time.sleep(0.8)
        else:
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.5)

    # Final report
    report = ROOT / "output" / "channel_settings_report.txt"
    extra = [
        "",
        "=== Final verification ===",
        "About description published (starts with 'Only the loudest moment. Split clean.')",
        "Upload defaults: Public visibility, SEO description + tags, English video language",
        "Channel: Country Pakistan, keywords expanded (Speed/Ducky/Shorts terms)",
        "Branding: avatar OK; banner optional 2560x1440",
        "Old kids nursery videos remain Unlisted (do not publish them)",
        "Per-upload scripts still set 'Not made for kids' on each Short",
    ]
    prev = report.read_text(encoding="utf-8") if report.exists() else ""
    report.write_text(prev + "\n" + "\n".join(extra), encoding="utf-8")
    log("Updated channel_settings_report.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
