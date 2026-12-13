"""Probe YouTube Studio Settings dialog for upload defaults controls."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

CHANNEL = "UChCQlZueYWjrFKhm4Oetqdw"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"


def dump(name: str) -> list[dict]:
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    items = ui.controls(hwnd)
    lines = [
        f"{it.get('type')} | {it.get('x')},{it.get('y')} {it.get('w')}x{it.get('h')} | {it.get('name')}"
        for it in items
        if it.get("y", 0) > 100 and it.get("y", 0) < 980
    ]
    (OUT / name).write_text("\n".join(lines), encoding="utf-8")
    keys = (
        "upload",
        "default",
        "kids",
        "channel",
        "audience",
        "tag",
        "categ",
        "language",
        "advanced",
        "keyword",
        "country",
        "permission",
        "community",
        "not made",
        "save",
        "entertainment",
        "gaming",
        "english",
        "description",
        "basic",
        "link",
    )
    print(f"=== {name} ({len(lines)} lines) ===", flush=True)
    for line in lines:
        low = line.lower()
        if any(k in low for k in keys):
            print(line.encode("ascii", "replace").decode("ascii"), flush=True)
    return items


def main() -> int:
    ui.setup_log(ROOT)
    ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/videos/upload")
    time.sleep(4)
    hwnd = s.studio_hwnd()
    if not hwnd:
        raise SystemExit("no studio hwnd")
    ui.focus(hwnd)
    time.sleep(1)
    items = dump("_probe_content.txt")

    sett = (
        ui.find_control(items, "settings", type_name="ListItem")
        or ui.find_control(items, "settings", type_name="Button")
        or ui.find_control(items, "settings")
    )
    print("settings ctrl:", sett, flush=True)
    if sett:
        ui.click(sett["x"] + 30, sett["y"] + max(sett["h"] // 2, 1))
        time.sleep(2.5)
    items = dump("_probe_settings_dialog.txt")

    # try Upload defaults tab
    if ui.find_control(items, "upload defaults") or ui.find_control(items, "upload default"):
        ud = ui.find_control(items, "upload defaults") or ui.find_control(items, "upload default")
        ui.click(ud["x"] + 20, ud["y"] + max(ud["h"] // 2, 1))
        time.sleep(2.0)
        dump("_probe_upload_defaults.txt")
    else:
        # scroll left nav in dialog / click Channel
        for needle in ("channel", "advanced settings", "community", "permissions"):
            hit = ui.find_control(items, needle)
            if hit and 150 < hit.get("y", 0) < 900:
                print("clicking", needle, hit, flush=True)
                ui.click(hit["x"] + 20, hit["y"] + max(hit["h"] // 2, 1))
                time.sleep(1.5)
                dump(f"_probe_{needle.replace(' ', '_')}.txt")
                items = ui.controls(hwnd)

    # Also open customization basic info
    ui.open_url(f"https://studio.youtube.com/channel/{CHANNEL}/editing/details")
    time.sleep(3.5)
    dump("_probe_basic_info.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
