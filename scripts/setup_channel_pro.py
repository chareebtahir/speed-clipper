"""Configure SPLITPEAK YouTube Studio for a professional Shorts channel.

Uses the live Settings modal + Customization pages (UIA), not dry-run APIs.
"""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _seo_channel import DESCRIPTION, KEYWORDS

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = "UChCQlZueYWjrFKhm4Oetqdw"
CONTENT_URL = f"https://studio.youtube.com/channel/{CHANNEL}/videos/upload"
CUSTOM_URL = f"https://studio.youtube.com/channel/{CHANNEL}/editing/details"
BRAND_URL = f"https://studio.youtube.com/channel/{CHANNEL}/editing/images"

DEFAULT_DESC = (
    "SPLITPEAK Shorts — loudest moment only. Speed / Ducky Bhai reactions, "
    "split clean with captions.\n\n"
    "New Shorts daily 1–4 PM PKT.\n\n"
    "#Shorts #IShowSpeed #DuckyBhai #Reaction #ViralShorts #SplitScreen"
)

DEFAULT_TAGS = (
    "SPLITPEAK, Shorts, IShowSpeed, Ducky Bhai, reaction, viral Shorts, "
    "split screen, GTA 6, gaming Shorts, funny moments"
)

EXTRA_KEYWORDS = [
    "Shorts",
    "IShowSpeed Shorts",
    "Ducky Bhai Shorts",
    "reaction Shorts",
    "GTA 6 Shorts",
    "viral gaming Shorts",
    "split screen reaction",
]

REPORT: list[str] = []
user32 = ctypes.windll.user32
user32.mouse_event.argtypes = [
    ctypes.c_uint,
    ctypes.c_uint,
    ctypes.c_uint,
    ctypes.c_int,
    ctypes.c_size_t,
]


def log(msg: str) -> None:
    REPORT.append(msg)
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dump(name: str) -> list[dict]:
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    items = ui.controls(hwnd)
    lines = [
        f"{it.get('type')} | {it.get('x')},{it.get('y')} {it.get('w')}x{it.get('h')} | {it.get('name')}"
        for it in items
        if it.get("y", 0) > 80
    ]
    (ROOT / "output" / f"settings_{name}.txt").write_text("\n".join(lines), encoding="utf-8")
    return items


def click_item(item: dict) -> None:
    ui.click(item["x"] + min(40, max(item["w"] // 2, 1)), item["y"] + max(item["h"] // 2, 1))
    time.sleep(0.7)


def wheel_at(x: int, y: int, notches: int = -4) -> None:
    user32.SetCursorPos(x, y)
    time.sleep(0.08)
    for _ in range(abs(notches)):
        user32.mouse_event(0x0800, 0, 0, -120 if notches < 0 else 120, 0)
        time.sleep(0.1)


def find_in(items: list[dict], *needles: str, type_name: str | None = None):
    return ui.find_control(items, *needles, type_name=type_name)


def fill_edit(hwnd: int, box: dict, text: str) -> None:
    ui.fill_control(hwnd, box, text)
    time.sleep(0.35)


def close_settings_if_open(items: list[dict] | None = None) -> None:
    items = items or ui.controls(s.studio_hwnd())
    close = find_in(items, "close", type_name="Button")
    # Settings dialog Close sits bottom-right ~1637,864
    if close and close.get("x", 0) > 1500 and close.get("y", 0) > 800:
        click_item(close)
        time.sleep(0.8)


def open_settings() -> list[dict]:
    ui.open_url(CONTENT_URL)
    time.sleep(4.0)
    hwnd = s.studio_hwnd()
    if not hwnd:
        raise RuntimeError("No Studio Chrome window")
    ui.focus(hwnd)
    time.sleep(0.6)
    items = ui.controls(hwnd)
    # Already open?
    if find_in(items, "upload defaults") or find_in(items, "general", type_name="MenuItem"):
        return dump("settings_open")
    close_settings_if_open(items)
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.4)
    items = ui.controls(hwnd)
    sett = (
        find_in(items, "settings", type_name="ListItem")
        or find_in(items, "settings", type_name="Button")
        or find_in(items, "settings")
    )
    if not sett:
        raise RuntimeError("Settings control not found")
    click_item(sett)
    for _ in range(8):
        time.sleep(0.7)
        items = ui.controls(hwnd)
        if find_in(items, "upload defaults") or find_in(items, "general", type_name="MenuItem"):
            return dump("settings_open")
    # retry click Settings button (often x~585 y~879)
    sett = find_in(ui.controls(hwnd), "settings", type_name="Button") or sett
    click_item(sett)
    time.sleep(2.0)
    items = dump("settings_open")
    if not find_in(items, "upload defaults") and not find_in(items, "general"):
        raise RuntimeError("Settings dialog did not open")
    return items


def save_settings() -> None:
    items = ui.controls(s.studio_hwnd())
    save = find_in(items, "save", type_name="Button")
    if save and save.get("x", 0) > 1600 and save.get("y", 0) > 800:
        click_item(save)
        time.sleep(1.8)
        log("Clicked Save")
    else:
        log("Save button not found")


def select_dropdown(button_needles: tuple[str, ...], option_needles: tuple[str, ...]) -> bool:
    hwnd = s.studio_hwnd()
    items = ui.controls(hwnd)
    btn = None
    for n in button_needles:
        btn = find_in(items, n, type_name="Button") or find_in(items, n)
        if btn and 400 < btn.get("y", 0) < 880:
            break
        btn = None
    if not btn:
        return False
    click_item(btn)
    time.sleep(0.9)
    items = ui.controls(hwnd)
    for n in option_needles:
        opt = find_in(items, n)
        if opt and 300 < opt.get("y", 0) < 950:
            click_item(opt)
            time.sleep(0.6)
            return True
    # type-to-filter then Enter for language/country lists
    ui.paste_text(option_needles[0].split()[0])
    time.sleep(0.5)
    items = ui.controls(hwnd)
    for n in option_needles:
        opt = find_in(items, n)
        if opt:
            click_item(opt)
            time.sleep(0.5)
            return True
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.3)
    return False


def setup_upload_defaults() -> None:
    log("--- Upload defaults ---")
    hwnd = s.studio_hwnd()
    items = ui.controls(hwnd)
    ud = find_in(items, "upload defaults")
    if not ud:
        log("Upload defaults menu missing")
        return
    click_item(ud)
    time.sleep(1.5)
    items = dump("upload_defaults_basic")

    # Basic info tab
    basic = find_in(items, "basic info", type_name="TabItem")
    if basic:
        click_item(basic)
        time.sleep(0.8)

    items = ui.controls(hwnd)
    # Leave default title blank so per-clip SEO titles win; clear if junk present
    title = find_in(items, "add a title that describes your video", type_name="Edit")
    if title:
        # Do not force a brand template into every title
        log("Default title field present (left blank for unique clip titles)")

    desc = find_in(items, "tell viewers about your video", type_name="Edit")
    if desc:
        fill_edit(hwnd, desc, DEFAULT_DESC)
        log("Default description set")
    else:
        log("Default description field not found")

    # Reveal tags + visibility
    wheel_at(1200, 700, -6)
    time.sleep(0.5)
    items = ui.controls(hwnd)

    if select_dropdown(("visibility select", "visibility"), ("public",)):
        log("Default visibility set to Public")
    else:
        log("Visibility dropdown not changed (may already be Public)")

    items = ui.controls(hwnd)
    tags = find_in(items, "tags", type_name="Edit")
    if tags and 400 < tags.get("y", 0) < 900:
        fill_edit(hwnd, tags, DEFAULT_TAGS)
        ui._tap(ui.VK_RETURN)
        log("Default tags set")
    else:
        log("Tags field not found after scroll")

    # Advanced: language
    items = ui.controls(hwnd)
    adv = find_in(items, "advanced settings", type_name="TabItem") or find_in(
        items, "advanced settings"
    )
    if adv:
        click_item(adv)
        time.sleep(1.2)
        dump("upload_defaults_advanced")
        if select_dropdown(
            ("video language select", "video language"),
            ("english (united states)", "english"),
        ):
            log("Video language set to English")
        else:
            log("Video language not set")
        if select_dropdown(
            ("title and description language select", "title and description language"),
            ("english (united states)", "english"),
        ):
            log("Title/description language set to English")
        else:
            log("Title/description language not set")
        # Comments already On — leave as-is
        items = ui.controls(hwnd)
        if find_in(items, "comments on"):
            log("Comments default: On (kept)")
    else:
        log("Advanced settings tab missing")


def setup_channel_settings() -> None:
    log("--- Channel settings ---")
    hwnd = s.studio_hwnd()
    items = ui.controls(hwnd)
    ch = find_in(items, "channel", type_name="MenuItem")
    if not ch or not (450 < ch.get("y", 0) < 700):
        log("Channel menu item not found")
        return
    click_item(ch)
    time.sleep(1.3)
    items = dump("channel_tab")

    # Country → Pakistan
    if select_dropdown(
        ("country of residence", "country"),
        ("pakistan",),
    ):
        log("Country set to Pakistan")
    else:
        log("Country left as-is (dropdown select failed)")

    # Keywords edit — append missing SEO terms
    items = ui.controls(hwnd)
    # scroll keywords into view if needed
    wheel_at(1200, 700, -3)
    time.sleep(0.4)
    items = ui.controls(hwnd)
    kw = find_in(items, "keywords", type_name="Edit")
    if kw and 500 < kw.get("y", 0) < 900:
        existing = " ".join(
            (it.get("name") or "").lower()
            for it in items
            if "press enter to edit" in (it.get("name") or "").lower()
        )
        to_add = [k for k in EXTRA_KEYWORDS if k.lower() not in existing]
        if to_add:
            fill_edit(hwnd, kw, ", ".join(to_add))
            ui._tap(ui.VK_RETURN)
            time.sleep(0.4)
            log(f"Added keywords: {', '.join(to_add)}")
        else:
            log("Channel keywords already cover core terms")
    else:
        # keywords chips already present from earlier SEO
        chips = [
            it.get("name")
            for it in items
            if "press enter to edit" in (it.get("name") or "").lower()
        ]
        if chips:
            log(f"Keywords chips present: {len(chips)}")
        else:
            log("Keywords field not found")


def setup_basic_info() -> None:
    log("--- Customization: Basic info ---")
    close_settings_if_open()
    ui.open_url(CUSTOM_URL)
    time.sleep(3.5)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    items = dump("customization")

    # Prefer Basic info tab/link
    for needle in ("basic info", "details"):
        hit = find_in(items, needle)
        if hit and 300 < hit.get("y", 0) < 700:
            click_item(hit)
            time.sleep(1.5)
            items = dump("basic_info")
            break

    # Left-nav Customization then Basic info
    if not find_in(items, "tell viewers about your channel", type_name="Edit"):
        cust = find_in(items, "customization", type_name="MenuItem")
        if cust:
            click_item(cust)
            time.sleep(1.5)
            items = ui.controls(hwnd)
        for needle in ("basic info",):
            hit = find_in(items, needle)
            if hit:
                click_item(hit)
                time.sleep(1.5)
                items = dump("basic_info2")

    box = find_in(items, "tell viewers about your channel", type_name="Edit") or find_in(
        items, "description", type_name="Edit"
    )
    if box and 150 < box.get("y", 0) < 900:
        fill_edit(hwnd, box, DESCRIPTION)
        log("Channel description filled")
        items = ui.controls(hwnd)
        pub = find_in(items, "publish", type_name="Button")
        if pub and 200 < pub.get("y", 0) < 550:
            click_item(pub)
            time.sleep(1.5)
            log("Clicked Publish on Basic info")
    else:
        log("Channel description field not found (may already be set; check About page)")

    # Links
    items = ui.controls(hwnd)
    add = find_in(items, "add a link", type_name="Button") or find_in(items, "add link")
    if add and 200 < add.get("y", 0) < 900:
        log("Add-link control visible — links can be managed manually if needed")
    else:
        log("Add-link not visible (links may already exist)")


def note_branding() -> None:
    log("--- Branding ---")
    ui.open_url(BRAND_URL)
    time.sleep(3.0)
    items = dump("branding")
    has_banner = any("banner" in (it.get("name") or "").lower() for it in items)
    has_pic = any("picture" in (it.get("name") or "").lower() for it in items)
    log(f"Branding page: banner_ui={has_banner}, picture_ui={has_pic}")
    log("Keep current avatar; add 2560x1440 banner when ready (Shorts brand look).")
    log(
        "Note: old nursery/kids videos on this channel are Unlisted — leave them "
        "Unlisted/Private so they do not dilute SPLITPEAK Shorts branding."
    )


def main() -> int:
    ui.setup_log(ROOT)
    open_settings()
    setup_upload_defaults()
    setup_channel_settings()
    save_settings()
    setup_basic_info()
    note_branding()
    out = ROOT / "output" / "channel_settings_report.txt"
    out.write_text("\n".join(REPORT), encoding="utf-8")
    log(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
