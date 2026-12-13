"""Shared Studio Chrome helpers (avoid circular imports)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui


def _chrome_has_studio_tab(hwnd: int) -> bool:
    try:
        for item in ui.controls(hwnd):
            if item.get("type") != "TabItem":
                continue
            name = (item.get("name") or "").lower()
            if (
                "youtube studio" in name
                or "channel content" in name
                or "channel dashboard" in name
                or "upload videos" in name
                or "video details" in name
            ):
                return True
    except Exception:
        return False
    return False


def activate_studio_tab(hwnd: int) -> bool:
    """Click a YouTube Studio tab if this Chrome window hosts one."""
    try:
        items = ui.controls(hwnd)
    except Exception:
        return False
    for item in items:
        if item.get("type") != "TabItem":
            continue
        name = (item.get("name") or "").lower()
        if (
            "youtube studio" in name
            or "channel content" in name
            or "channel dashboard" in name
            or "upload videos" in name
        ):
            ui.focus(hwnd)
            ui.click(item["x"] + max(item["w"] // 2, 1), item["y"] + max(item["h"] // 2, 1))
            time.sleep(0.6)
            return True
    return False


def studio() -> int:
    for _ in range(30):
        for h, t, _c in ui._windows():
            low = (t or "").lower()
            if "google chrome" not in low:
                continue
            if any(bad in low for bad in ("whatsapp", "cursor agents", "0.0.0.4")):
                continue
            if (
                "youtube studio" in low
                or "creator studio" in low
                or "channel content" in low
                or "channel customization" in low
                or "studio.youtube.com" in low
                or "video details" in low
                or "upload videos" in low
                or low.startswith("youtube studio")
            ):
                return h
            # Same Profile 4 window often titled "TikTok Studio" while Studio is another tab
            if "tiktok" in low and _chrome_has_studio_tab(h):
                activate_studio_tab(h)
                return h
            if "areeb (zs)" in low and _chrome_has_studio_tab(h):
                activate_studio_tab(h)
                return h
        time.sleep(0.5)
    # Never fall back to a normal youtube.com watch tab.
    for hwnd, title, _cls in ui._windows():
        if "YouTube Studio" in (title or "") and "Google Chrome" in (title or ""):
            return hwnd
        if "Google Chrome" in (title or "") and _chrome_has_studio_tab(hwnd):
            activate_studio_tab(hwnd)
            return hwnd
    raise RuntimeError("YouTube Studio Chrome window not found")


def dismiss_leave_site() -> None:
    for hwnd, title, _cls in ui._windows():
        if "leave site" not in (title or "").lower():
            continue
        ui.focus(hwnd)
        time.sleep(0.25)
        try:
            items = ui.controls(hwnd)
        except Exception:
            items = []
        cancel = ui.find_control(items, "cancel", type_name="Button")
        if cancel:
            ui.click(cancel["x"] + cancel["w"] // 2, cancel["y"] + cancel["h"] // 2)
        else:
            ui._tap(ui.VK_ESCAPE)
        time.sleep(0.5)
