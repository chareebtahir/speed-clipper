"""End-to-end: capture → multi-signal clip → package → review queue → (optional) upload."""
from __future__ import annotations

import json
import logging
import os
import uuid
from pathlib import Path
from typing import Any

from . import dedupe
from .capture import capture_new_for_channel
from .config import enabled_channels, get_channel, load_config, project_root, resolve_path
from .edit.render import render_clip
from .learn.analytics import apply_learned_weights, fetch_youtube_stats, record_performance, reweight_signals, weekly_report
from .llm import LLMClient
from .logging_setup import setup_logging
from .package.metadata import generate_packaging
from .queue.jobs import JobQueue
from .review.queue import decide, enqueue_for_review
from .signals.combine import score_windows, select_candidates
from .signals.transcript import transcribe
from .upload import stubs as upload_stubs
from .upload.youtube import upload_approved_clips

log = logging.getLogger("speedclip.pipeline")


def run_pipeline(
    stages: list[str] | None = None,
    max_videos: int = 1,
    channel_id: str | None = None,
) -> dict[str, Any]:
    cfg = load_config()
    root = project_root()
    logs_dir = resolve_path(cfg, "logs_dir", "logs")
    setup_logging(logs_dir)
    learning_dir = resolve_path(cfg, "learning_dir", "data/learning")
    cfg = apply_learned_weights(cfg, learning_dir)

    stages = stages or ["capture", "clip", "upload", "learn"]
    summary: dict[str, Any] = {"dry_run": cfg.get("dry_run", True), "stages": stages}

    jobs = JobQueue(resolve_path(cfg, "jobs_dir", "data/jobs"))
    llm = LLMClient(cfg)
    channels = enabled_channels(cfg)
    if channel_id:
        channels = [c for c in channels if c.get("id") == channel_id]
        if not channels:
            raise RuntimeError(f"Channel not found/enabled: {channel_id}")

    if "capture" in stages or "clip" in stages:
        downloads = []
        processed = root / (cfg.get("paths") or {}).get("processed_log", "data/processed.json")
        for channel in channels:
            ch_dir = resolve_path(cfg, "data_dir", "data") / "channels" / channel["id"]
            if "capture" in stages:
                found = capture_new_for_channel(
                    channel, cfg, ch_dir, processed, max_downloads=max_videos
                )
                downloads.extend(found)
                for d in found:
                    jobs.enqueue("clip_video", d)
        summary["downloaded"] = len(downloads)

        # Also enqueue from existing raw folders if no new downloads (useful for testing)
        if max_videos and "clip" in stages:
            pending_jobs = jobs.list_jobs("pending")
            if not pending_jobs:
                for channel in channels:
                    raw = resolve_path(cfg, "data_dir", "data") / "channels" / channel["id"] / "raw"
                    if not raw.exists():
                        continue
                    for vid_dir in sorted(raw.iterdir()):
                        mp4s = list(vid_dir.glob("*.mp4"))
                        if not mp4s:
                            continue
                        chat = list(vid_dir.glob("*live_chat*"))
                        jobs.enqueue(
                            "clip_video",
                            {
                                "video_id": vid_dir.name,
                                "video_path": str(mp4s[0]),
                                "chat_path": str(chat[0]) if chat else None,
                                "channel_id": channel["id"],
                                "channel_name": channel.get("name"),
                                "credit_line": channel.get("credit_line", ""),
                                "url": f"https://www.youtube.com/watch?v={vid_dir.name}",
                                "title": vid_dir.name,
                            },
                        )
                        if len(jobs.list_jobs("pending")) >= max_videos:
                            break

        def handle_clip(job):
            return clip_one_video(job.payload, cfg, llm, root)

        processed_jobs = jobs.process_pending({"clip_video": handle_clip}, max_jobs=max_videos)
        summary["clip_jobs"] = [
            {"id": j.id, "status": j.status, "error": j.error, "result": j.result} for j in processed_jobs
        ]

    if "upload" in stages:
        approved = root / "output" / "approved"
        uploaded = root / "output" / "uploaded"
        uploaded.mkdir(parents=True, exist_ok=True)
        creds = resolve_path(cfg, "credentials_dir", "credentials")
        summary["uploads"] = upload_approved_clips(approved, uploaded, cfg, creds)
        # Stubs for other platforms on approved items (no-op TODOs)
        for meta in approved.glob("*/*/meta.json"):
            data = json.loads(meta.read_text(encoding="utf-8"))
            if (cfg.get("upload") or {}).get("instagram"):
                upload_stubs.upload_instagram(data, cfg)
            if (cfg.get("upload") or {}).get("tiktok"):
                upload_stubs.upload_tiktok(data, cfg)
            if (cfg.get("upload") or {}).get("facebook"):
                upload_stubs.upload_facebook(data, cfg)

    if "learn" in stages:
        summary["learning"] = run_learning(cfg, root)

    summary["llm_cost"] = llm.cost_summary()
    log.info("Pipeline done. LLM cost estimate: %s", summary["llm_cost"])
    return summary


def clip_one_video(payload: dict[str, Any], cfg: dict[str, Any], llm: LLMClient, root: Path) -> dict[str, Any]:
    video_path = Path(payload["video_path"])
    video_id = payload.get("video_id") or video_path.stem
    channel_id = payload.get("channel_id") or "unknown"
    channel = get_channel(cfg, channel_id) or {
        "id": channel_id,
        "name": payload.get("channel_name") or channel_id,
        "credit_line": payload.get("credit_line"),
        "language": payload.get("language"),
        "caption_script": payload.get("caption_script") or "latin",
    }
    channel_name = channel.get("name") or payload.get("channel_name") or channel_id
    credit = payload.get("credit_line") or channel.get("credit_line") or f"Clipped from {channel_name} — used with written permission."
    source_url = payload.get("url") or f"https://www.youtube.com/watch?v={video_id}"
    chat_path = payload.get("chat_path")

    if dedupe.is_video_clipped(root, video_id) and not (payload.get("force") or dedupe.force_reclip()):
        log.info("SKIP %s: already clipped before (set SPEEDCLIP_FORCE_RECLIP=1 to override)", video_id)
        return {"video_id": video_id, "clips": [], "skipped": "already_clipped"}

    work = root / "data" / "channels" / channel_id / "work" / video_id
    work.mkdir(parents=True, exist_ok=True)
    cache = work / "transcript.json"

    log.info("Transcribing %s (lang=%s)", video_id, channel.get("language") or "auto")
    transcript = transcribe(
        video_path,
        cfg,
        cache_path=cache,
        language=channel.get("language"),
    )

    log.info("Scoring windows for %s", video_id)
    scored = score_windows(str(video_path), transcript, chat_path, cfg, channel=channel, llm=llm)
    (work / "scored_windows.json").write_text(json.dumps(scored[:80], indent=2), encoding="utf-8")

    log.info("LLM ranking candidates for %s", video_id)
    candidates = select_candidates(scored, llm, cfg, channel=channel)
    min_score = int((cfg.get("clipping") or {}).get("min_viral_score", 0) or 0)
    if min_score:
        before = len(candidates)
        candidates = [c for c in candidates if int(c.get("viral_score") or 0) >= min_score]
        log.info("Quality gate viral_score>=%d: %d/%d kept", min_score, len(candidates), before)

    # Align transcript excerpt + hook to the final cut times
    from .signals.transcript import transcript_text_for_window
    from .signals.combine import _default_hook, _hook_language, _normalize_hook

    hook_lang = _hook_language(channel)
    for cand in candidates:
        st = float(cand.get("start_time", cand.get("start", 0)))
        en = float(cand.get("end_time", cand.get("end", st + 20)))
        cand["transcript_excerpt"] = transcript_text_for_window(transcript, st, en)[:1200]
        hook = str(cand.get("hook_on_screen") or "")
        if not hook or hook.upper() in {"WAIT FOR IT", "WATCH THIS"}:
            cand["hook_on_screen"] = _normalize_hook(
                _default_hook(cand, hook_lang), hook_lang, cfg
            )

    pending = root / "output" / "pending" / channel_id / video_id
    review_root = root / "output" / "review"
    rendered = []
    dedupe.mark_video_clipped(root, video_id, channel_id, len(candidates), status="rendering")
    for i, cand in enumerate(candidates, 1):
        clip_id = f"{video_id}_{i:02d}_{uuid.uuid4().hex[:6]}"
        out_dir = pending / clip_id
        result = render_clip(video_path, cand, transcript, out_dir, cfg, clip_index=i)
        packaging = generate_packaging(result, llm, cfg, channel_name, credit, source_url)
        meta = {
            **result,
            "clip_id": clip_id,
            "video_id": video_id,
            "channel_id": channel_id,
            "channel_name": channel_name,
            "credit_line": credit,
            "source_url": source_url,
            "packaging": packaging,
            "moment_type": cand.get("moment_type"),
            "risk_flags": cand.get("risk_flags") or result.get("risk_flags") or {},
            "language": transcript.get("language"),
            "caption_script": channel.get("caption_script"),
        }
        meta_path = out_dir / "meta.json"
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        review_meta = enqueue_for_review(meta, review_root, channel_id)
        if os.environ.get("SPEEDCLIP_AUTO_APPROVE", "").strip().lower() in {"1", "true", "yes"}:
            approved_dir = root / "output" / "approved"
            rejected_dir = root / "output" / "rejected"
            approved_dir.mkdir(parents=True, exist_ok=True)
            decide(
                review_meta,
                "approve",
                title_index=0,
                approved_dir=approved_dir,
                rejected_dir=rejected_dir,
            )
        rendered.append({
            "clip_id": clip_id,
            "score": meta.get("viral_score"),
            "moment_type": meta.get("moment_type"),
            "risk_flags": meta.get("risk_flags"),
            "path": meta.get("clip_path"),
        })

    dedupe.mark_video_clipped(root, video_id, channel_id, len(rendered))
    cost = llm.cost_summary()
    (work / "llm_cost.json").write_text(json.dumps(cost, indent=2), encoding="utf-8")
    log.info("Rendered %d clips for %s | est. LLM cost $%.5f", len(rendered), video_id, cost.get("estimated_usd", 0))
    return {"video_id": video_id, "clips": rendered, "llm_cost": cost}


def run_learning(cfg: dict[str, Any], root: Path) -> dict[str, Any]:
    learning_dir = resolve_path(cfg, "learning_dir", "data/learning")
    creds = resolve_path(cfg, "credentials_dir", "credentials")
    uploaded = root / "output" / "uploaded"
    video_ids = []
    metas = []
    for meta_path in uploaded.glob("*/*/meta.json"):
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        vid = data.get("youtube_video_id")
        if vid:
            video_ids.append(vid)
            metas.append(data)
    stats_list = fetch_youtube_stats(creds, video_ids) if video_ids and not cfg.get("dry_run") else []
    by_id = {s["video_id"]: s for s in stats_list}
    for m in metas:
        st = by_id.get(m.get("youtube_video_id") or "", {})
        if st:
            record_performance(learning_dir, m, st)
    min_samples = int((cfg.get("learning") or {}).get("min_samples_before_reweight", 20))
    weights = reweight_signals(learning_dir, cfg, min_samples=min_samples)
    report = weekly_report(learning_dir)
    return {"weights": weights, "report_preview": report[:500]}
