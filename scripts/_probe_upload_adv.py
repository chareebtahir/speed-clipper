"""Deep-probe Upload defaults Basic + Advanced inside Settings modal."""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

CHANNEL = "UChCQlZueYWjrFKhm4Oetqdw"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
user32 = ctypes.windll.user32
user32.mouse_event.argtypes = [
    ctypes.c_uint,
    ctypes.c_uint,
    ctypes.c_uint,
    ctypes.c_int,
    ctypes.c_size_t,
]


def dump(name: str) -> list[dict]:
    hwnd = s.studio_hwnd()
    items = ui.controls(hwnd)
    lines = [
        f"{it.get('type')} | {it.get('x')},{it.get('y')} {it.get('w')}x{it.get('h')} | {it.get('name')}"
        for it in items
        if 350 < it.get("y", 0) < 930 and 620 < it.get("x", 0) < 1900
    ]
    (OUT / name).write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {name} ({len(lines)})", flush=True)
    for line in lines:
        low = line.lower()
        if any(
            k in low
            for k in (
                "edit",
                "radio",
                "kids",
                "audience",
                "tag",
                "categ",
                "language",
                "title",
                "desc",
                "advanced",
                "basic",
                "save",
                "made for",
                "entertainment",
                "gaming",
                "english",
                "keyword",
                "country",
                "visibility",
                "public",
                "comment",
            )
        ):
            print(line.encode("ascii", "replace").decode("ascii"), flush=True)
    return items


def click_item(item: dict) -> None:
    ui.click(item["x"] + min(40, max(item["w"] // 2, 1)), item["y"] + max(item["h"] // 2, 1))
    time.sleep(0.8)


def wheel(n: int = -6) -> None:
    user32.SetCursorPos(1200, 650)
    time.sleep(0.1)
    for _ in range(abs(n)):
        user32.mouse_event(0x0800, 0, 0, -120 if n < 0 else 120, 0)
        time.sleep(0.12)


def open_settings() -> list[dict]:
    ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/videos/upload")
    time.sleep(4)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    time.sleep(0.5)
    items = ui.controls(hwnd)
    # close leftover settings if open
    close = ui.find_control(items, "close", type_name="Button")
    if close and close.get("y", 0) > 800 and close.get("x", 0) > 1500:
        click_item(close)
        time.sleep(0.5)
        items = ui.controls(hwnd)
    sett = ui.find_control(items, "settings", type_name="ListItem") or ui.find_control(
        items, "settings", type_name="Button"
    )
    if not sett:
        raise RuntimeError("Settings not found")
    click_item(sett)
    time.sleep(2.0)
    return ui.controls(hwnd)


def main() -> int:
    ui.setup_log(ROOT)
    items = open_settings()
    dump("_ud_general.txt")

    ud = ui.find_control(items, "upload defaults")
    if not ud:
        raise RuntimeError("Upload defaults menu missing")
    click_item(ud)
    time.sleep(1.5)
    dump("_ud_basic.txt")

    # scroll inside dialog to reveal more fields
    for i in range(4):
        wheel(-5)
        time.sleep(0.4)
        dump(f"_ud_basic_scroll{i}.txt")

    items = ui.controls(s.studio_hwnd())
    adv = ui.find_control(items, "advanced settings", type_name="TabItem") or ui.find_control(
        items, "advanced settings"
    )
    if adv:
        click_item(adv)
        time.sleep(1.5)
        dump("_ud_advanced.txt")
        for i in range(5):
            wheel(-5)
            time.sleep(0.4)
            dump(f"_ud_advanced_scroll{i}.txt")

    # Channel tab
    items = ui.controls(s.studio_hwnd())
    ch = ui.find_control(items, "channel", type_name="MenuItem")
    if ch and 450 < ch.get("y", 0) < 700:
        click_item(ch)
        time.sleep(1.2)
        dump("_ud_channel.txt")
        for i in range(3):
            wheel(-5)
            time.sleep(0.3)
            dump(f"_ud_channel_scroll{i}.txt")

    # Customization: click Basic info via Customization menu then tab
    close = ui.find_control(ui.controls(s.studio_hwnd()), "close", type_name="Button")
    if close and close.get("x", 0) > 1500:
        click_item(close)
        time.sleep(0.8)

    ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/editing/details")
    time.sleep(3.5)
    items = dump("_cust_details.txt")
    # try tabs
    for needle in ("basic info", "branding", "layout", "profile"):
        hit = ui.find_control(items, needle)
        if hit:
            print("found tab", needle, hit, flush=True)
            click_item(hit)
            time.sleep(1.5)
            dump(f"_cust_{needle.replace(' ', '_')}.txt")
            items = ui.controls(s.studio_hwnd())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
