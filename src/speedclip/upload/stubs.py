"""TODO stubs for non-YouTube platforms — intentionally not implemented yet."""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("speedclip.upload.stubs")


def upload_instagram(clip_meta: dict[str, Any], cfg: dict[str, Any]) -> None:
    # TODO: Instagram Graph API / Meta content publishing for Reels
    log.info("TODO Instagram upload stub — skipped for %s", clip_meta.get("clip_id"))


def upload_tiktok(clip_meta: dict[str, Any], cfg: dict[str, Any]) -> None:
    # TODO: TikTok Content Posting API
    log.info("TODO TikTok upload stub — skipped for %s", clip_meta.get("clip_id"))


def upload_facebook(clip_meta: dict[str, Any], cfg: dict[str, Any]) -> None:
    # TODO: Facebook Graph API Reels publishing
    log.info("TODO Facebook upload stub — skipped for %s", clip_meta.get("clip_id"))
