"""Pull YouTube Analytics and adjust signal weights over time."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.learn")


def fetch_youtube_stats(credentials_dir: Path, video_ids: list[str]) -> list[dict[str, Any]]:
    """Basic public stats via Data API (views/likes/comments). Analytics API for watch-time when available."""
    if not video_ids:
        return []
    try:
        from ..upload.youtube import get_youtube_service

        youtube = get_youtube_service(credentials_dir)
        resp = (
            youtube.videos()
            .list(part="statistics,snippet", id=",".join(video_ids[:50]))
            .execute()
        )
        out = []
        for item in resp.get("items", []):
            stats = item.get("statistics") or {}
            out.append(
                {
                    "video_id": item["id"],
                    "title": (item.get("snippet") or {}).get("title"),
                    "views": int(stats.get("viewCount", 0)),
                    "likes": int(stats.get("likeCount", 0)),
                    "comments": int(stats.get("commentCount", 0)),
                }
            )
        return out
    except Exception as e:
        log.warning("Could not fetch YouTube stats: %s", e)
        return []


def record_performance(
    learning_dir: Path,
    clip_meta: dict[str, Any],
    stats: dict[str, Any],
) -> Path:
    learning_dir.mkdir(parents=True, exist_ok=True)
    path = learning_dir / "performance.jsonl"
    row = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "clip_id": clip_meta.get("clip_id"),
        "channel_id": clip_meta.get("channel_id"),
        "viral_score": clip_meta.get("viral_score"),
        "signal_scores": clip_meta.get("signal_scores"),
        "hook_on_screen": clip_meta.get("hook_on_screen"),
        "pick_reason": clip_meta.get("pick_reason"),
        "stats": stats,
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return path


def reweight_signals(learning_dir: Path, cfg: dict[str, Any], min_samples: int = 20) -> dict[str, float]:
    """Simple correlation-style reweight from stored performance."""
    path = learning_dir / "performance.jsonl"
    if not path.exists():
        return dict(_current_weights(cfg))

    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    if len(rows) < min_samples:
        log.info("Only %d samples; need %d before reweight", len(rows), min_samples)
        return dict(_current_weights(cfg))

    # Engagement proxy = views + 5*likes
    keys = ["transcript", "audio", "chat", "visual"]
    weighted = {k: 0.0 for k in keys}
    total_eng = 0.0
    for r in rows:
        eng = float((r.get("stats") or {}).get("views", 0)) + 5.0 * float(
            (r.get("stats") or {}).get("likes", 0)
        )
        sig = r.get("signal_scores") or {}
        for k in keys:
            weighted[k] += eng * float(sig.get(k, 0))
        total_eng += eng

    if total_eng <= 0:
        return dict(_current_weights(cfg))

    raw = {k: weighted[k] / total_eng for k in keys}
    s = sum(raw.values()) or 1.0
    new_w = {k: round(raw[k] / s, 3) for k in keys}
    out = learning_dir / "weights.json"
    out.write_text(
        json.dumps({"updated_at": datetime.now(timezone.utc).isoformat(), "weights": new_w}, indent=2),
        encoding="utf-8",
    )
    log.info("Updated signal weights: %s", new_w)
    return new_w


def apply_learned_weights(cfg: dict[str, Any], learning_dir: Path) -> dict[str, Any]:
    path = learning_dir / "weights.json"
    if not path.exists():
        return cfg
    data = json.loads(path.read_text(encoding="utf-8"))
    w = data.get("weights") or {}
    cfg.setdefault("signals", {})
    if "transcript" in w:
        cfg["signals"]["transcript_weight"] = w["transcript"]
    if "audio" in w:
        cfg["signals"]["audio_energy_weight"] = w["audio"]
    if "chat" in w:
        cfg["signals"]["chat_weight"] = w["chat"]
    if "visual" in w:
        cfg["signals"]["visual_weight"] = w["visual"]
    return cfg


def weekly_report(learning_dir: Path, out_path: Path | None = None) -> str:
    path = learning_dir / "performance.jsonl"
    lines = []
    if path.exists():
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            try:
                ts = datetime.fromisoformat(row["ts"])
            except Exception:
                continue
            if ts >= cutoff:
                lines.append(row)

    report = ["# Speed Clipper — Weekly Report", ""]
    report.append(f"Clips with stats (7d): {len(lines)}")
    if lines:
        views = sum(int((r.get("stats") or {}).get("views", 0)) for r in lines)
        likes = sum(int((r.get("stats") or {}).get("likes", 0)) for r in lines)
        report.append(f"Total views: {views}")
        report.append(f"Total likes: {likes}")
        # Top hooks
        hooks = {}
        for r in lines:
            h = r.get("hook_on_screen") or "?"
            hooks[h] = hooks.get(h, 0) + int((r.get("stats") or {}).get("views", 0))
        top = sorted(hooks.items(), key=lambda x: x[1], reverse=True)[:5]
        report.append("")
        report.append("## Top hooks by views")
        for h, v in top:
            report.append(f"- {h}: {v}")
        # Signal averages for top half
        ranked = sorted(lines, key=lambda r: int((r.get("stats") or {}).get("views", 0)), reverse=True)
        top_half = ranked[: max(1, len(ranked) // 2)]
        keys = ["transcript", "audio", "chat", "visual"]
        avgs = {}
        for k in keys:
            vals = [float((r.get("signal_scores") or {}).get(k, 0)) for r in top_half]
            avgs[k] = round(sum(vals) / max(1, len(vals)), 3)
        report.append("")
        report.append("## Avg signal scores among top performers")
        for k, v in avgs.items():
            report.append(f"- {k}: {v}")
    else:
        report.append("No performance data yet. Upload clips and re-run learning.")

    text = "\n".join(report) + "\n"
    out = out_path or (learning_dir / "weekly_report.md")
    out.write_text(text, encoding="utf-8")
    log.info("Wrote weekly report %s", out)
    return text


def _current_weights(cfg: dict[str, Any]) -> dict[str, float]:
    s = cfg.get("signals") or {}
    return {
        "transcript": float(s.get("transcript_weight", 0.3)),
        "audio": float(s.get("audio_energy_weight", 0.25)),
        "chat": float(s.get("chat_weight", 0.25)),
        "visual": float(s.get("visual_weight", 0.2)),
    }
