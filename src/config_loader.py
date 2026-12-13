"""Load and validate config.yaml."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .paths import ROOT, resolve


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    cfg_path = Path(path) if path else ROOT / "config.yaml"
    with cfg_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    pipeline = cfg.setdefault("pipeline", {})
    for key in (
        "log_file",
        "processed_log",
        "downloads_dir",
        "pending_dir",
        "uploaded_dir",
    ):
        if key in pipeline:
            pipeline[key] = str(resolve(pipeline[key]))

    youtube = cfg.setdefault("youtube", {})
    for key in ("client_secrets_file", "token_file"):
        if key in youtube:
            youtube[key] = str(resolve(youtube[key]))

    return cfg


def enabled_channels(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    return [c for c in cfg.get("channels", []) if c.get("enabled", True)]
