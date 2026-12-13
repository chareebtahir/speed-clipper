"""Desktop notifications for new LIVE clips."""
from __future__ import annotations

import logging

log = logging.getLogger("speedclip.live.notify")


def notify(title: str, message: str) -> None:
    try:
        from plyer import notification

        notification.notify(title=title, message=message, app_name="Speed Clipper", timeout=8)
        return
    except Exception as e:
        log.debug("plyer notify failed: %s", e)
    # Windows fallback
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, message, title, 0x40)  # type: ignore[attr-defined]
    except Exception:
        log.info("NOTIFY %s — %s", title, message)
