"""TODO stubs for future social uploads. Not implemented yet."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("speed_clipper")


def upload_instagram_pending(cfg: dict[str, Any]) -> None:
    # TODO: Instagram Reels upload (Graph API / Meta Business). Needs app review + Page token.
    logger.debug("Instagram upload stub — not implemented yet")


def upload_tiktok_pending(cfg: dict[str, Any]) -> None:
    # TODO: TikTok Content Posting API. Needs TikTok developer app + user auth.
    logger.debug("TikTok upload stub — not implemented yet")


def upload_facebook_pending(cfg: dict[str, Any]) -> None:
    # TODO: Facebook Reels via Graph API. Needs Meta app + Page permissions.
    logger.debug("Facebook upload stub — not implemented yet")
