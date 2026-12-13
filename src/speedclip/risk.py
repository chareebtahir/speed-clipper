"""Risk flag helpers + platform monetization warnings."""
from __future__ import annotations

from typing import Any


PLATFORM_WARNING = (
    "Flagged clips may be age-restricted or demonetized on YouTube, Instagram, "
    "TikTok, and Facebook. Review carefully before approving."
)


def summarize_flags(meta: dict[str, Any]) -> list[str]:
    rf = meta.get("risk_flags") or {}
    labels = []
    if rf.get("strong_language"):
        labels.append("strong language")
    if rf.get("adult_double_meaning"):
        labels.append("adult double meaning")
    if rf.get("violence_smashing"):
        labels.append("violence / smashing")
    if rf.get("sensitive_emotional"):
        labels.append("sensitive / emotional")
    return labels


def warning_text(cfg: dict[str, Any] | None = None) -> str:
    risk = (cfg or {}).get("risk") or {}
    if not risk.get("show_platform_warnings", True):
        return ""
    return (risk.get("platform_warning") or PLATFORM_WARNING).strip()


def any_risk(meta: dict[str, Any]) -> bool:
    return bool(summarize_flags(meta))
