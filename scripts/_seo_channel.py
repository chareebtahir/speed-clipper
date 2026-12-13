"""Fill SPLITPEAK channel description and keywords in YouTube Studio Customization."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

CUSTOM_URL = "https://studio.youtube.com/channel/UChCQlZueYWjrFKhm4Oetqdw/editing/details"

DESCRIPTION = """Only the loudest moment. Split clean.

SPLITPEAK posts vertical Shorts of IShowSpeed and Ducky Bhai reaction moments: source on top, reaction underneath, captions at the bottom. Every clip is a clean cut of the scream, punchline, or fail — nothing padded.

Watch for:
• Ducky Bhai reaction Shorts
• IShowSpeed GTA / stream reactions
• Split-screen viral gaming moments
• High-energy Shorts with on-screen captions

New Shorts daily at 1:00, 2:00, 3:00, and 4:00 PM Pakistan time.

Ducky Bhai clips are used with written permission. Speed clips are fair-use reaction edits.

#Shorts #IShowSpeed #DuckyBhai #Reaction #GTA6 #ViralShorts #SplitScreen"""

KEYWORDS = (
    "SPLITPEAK, IShowSpeed Shorts, Ducky Bhai Shorts, Speed reaction, "
    "Ducky Bhai reaction, GTA 6 Shorts, viral gaming Shorts, split screen reaction, "
    "funny stream moments, Pakistan Shorts, reaction clips"
)


def _find_edit(items, *needles):
    return ui.find_control(items, *needles, type_name="Edit")


def main() -> int:
    ui.setup_log(s.ROOT)
    ui.open_url(CUSTOM_URL)
    deadline = time.time() + 30
    hwnd = None
    while time.time() < deadline:
        hwnd = s.studio_hwnd()
        if hwnd:
            break
        for handle, title, _cls in ui._windows():
            if "Google Chrome" in title and ("Studio" in title or "YouTube" in title):
                hwnd = handle
                break
        if hwnd:
            break
        time.sleep(1)
    if not hwnd:
        raise RuntimeError("No Chrome Studio window")
    ui.focus(hwnd)
    time.sleep(2.5)
    # Wait for details form
    box = None
    for _ in range(20):
        items = ui.controls(hwnd)
        box = (
            _find_edit(items, "tell viewers about your channel")
            or _find_edit(items, "description")
            or ui.find_control(items, "description", type_name="Edit")
        )
        if box and 150 < box.get("y", 0) < 900:
            break
        time.sleep(1)
        box = None
    dump = Path(__file__).resolve().parents[1] / "output" / "seo_form.txt"
    lines = [
        f"{item.get('type')} | {item.get('y')} | {item.get('name')}"
        for item in ui.controls(hwnd)
        if item.get("type") in {"Edit", "Button", "Text"} and item.get("y", 0) > 100
    ]
    dump.write_text("\n".join(lines[:80]), encoding="utf-8")
    if not box:
        # try scroll / click Description label
        label = ui.find_control(ui.controls(hwnd), "description", type_name="Text")
        if label:
            ui.click(label["x"] + 40, label["y"] + 40)
            time.sleep(0.3)
            box = _find_edit(ui.controls(hwnd), "tell viewers", "description")
    if not box:
        raise TimeoutError("Channel description box not found; see seo_form.txt")
    ui.fill_control(hwnd, box, DESCRIPTION)
    time.sleep(0.5)
    # Keywords
    items = ui.controls(hwnd)
    kw = _find_edit(items, "enter a keyword", "keywords") or ui.find_control(items, "keyword", type_name="Edit")
    if not kw:
        show = ui.find_control(items, "show more") or ui.find_control(items, "advanced")
        if show:
            ui.click(show["x"] + 20, show["y"] + show["h"] // 2)
            time.sleep(0.6)
            items = ui.controls(hwnd)
            kw = _find_edit(items, "enter a keyword", "keywords") or ui.find_control(items, "keyword", type_name="Edit")
    if kw:
        ui.fill_control(hwnd, kw, KEYWORDS)
        time.sleep(0.3)
        ui._tap(ui.VK_RETURN)
    else:
        ui.log.warning("Keywords field not found")
    # Publish
    pub = ui.find_control(ui.controls(hwnd), "publish", type_name="Button")
    if pub and 200 < pub.get("y", 0) < 900:
        ui.click(pub["x"] + pub["w"] // 2, pub["y"] + pub["h"] // 2)
        time.sleep(2)
        ui.log.info("Published channel SEO")
    else:
        ui.log.warning("Publish button not found — description was filled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
