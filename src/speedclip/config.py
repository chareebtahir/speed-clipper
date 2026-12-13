"""Load and validate config.yaml + environment secrets."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def project_root() -> Path:
    return ROOT


def load_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or (ROOT / "config.yaml")
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg["_root"] = str(ROOT)
    cfg["dry_run"] = _env_bool("DRY_RUN", cfg.get("dry_run", True))
    # Secrets from env (never commit)
    cfg.setdefault("llm", {})
    cfg["llm"]["_openai_api_key"] = os.getenv("OPENAI_API_KEY", "").strip()
    cfg["llm"]["_gemini_api_key"] = os.getenv("GEMINI_API_KEY", "").strip()
    return cfg


def resolve_path(cfg: dict[str, Any], key: str, default: str) -> Path:
    rel = (cfg.get("paths") or {}).get(key, default)
    p = Path(rel)
    if not p.is_absolute():
        p = ROOT / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def enabled_channels(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    return [c for c in cfg.get("channels", []) if c.get("enabled", True)]


def get_channel(cfg: dict[str, Any], channel_id: str) -> dict[str, Any] | None:
    for c in cfg.get("channels", []) or []:
        if c.get("id") == channel_id:
            return c
    return None


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def resolve_llm_provider(cfg: dict[str, Any]) -> str:
    """auto → openai/gemini if key present, else ollama."""
    llm = cfg.get("llm") or {}
    provider = (llm.get("provider") or "auto").strip().lower()
    if provider != "auto":
        return provider
    if llm.get("_openai_api_key"):
        return "openai"
    if llm.get("_gemini_api_key"):
        return "gemini"
    return "ollama"
