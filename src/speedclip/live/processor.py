"""LIVE mode orchestrator: record chunks → score → wait for moment finish → cut → review."""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from ..config import enabled_channels, get_channel, load_config, project_root, resolve_path
from ..edit.render import render_clip
from ..hub.progress import write_progress
from ..llm import LLMClient
from ..logging_setup import setup_logging
from ..package.metadata import generate_packaging
from ..queue.jobs import JobQueue
from ..review.queue import enqueue_for_review
from ..signals.combine import score_windows, select_candidates
from ..signals.transcript import transcribe
from ..util import yt_dlp_cmd
from .notify import notify
from .recorder import record_rolling_chunks

log = logging.getLogger("speedclip.live")


def probe_live_status(url: str) -> dict[str, Any]:
    """Return yt-dlp live_status / id / title for a URL (best-effort)."""
    try:
        proc = subprocess.run(
            [*yt_dlp_cmd(), "--skip-download", "--print", "%(id)s\t%(live_status)s\t%(title)s", "--no-playlist", url],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        line = (proc.stdout or "").strip().splitlines()
        if not line:
            return {"id": _video_id_from_url(url), "live_status": "", "title": ""}
        parts = line[0].split("\t", 2)
        return {
            "id": parts[0] if parts else _video_id_from_url(url),
            "live_status": parts[1] if len(parts) > 1 else "",
            "title": parts[2] if len(parts) > 2 else "",
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("live probe failed: %s", exc)
        return {"id": _video_id_from_url(url), "live_status": "", "title": ""}


def _video_id_from_url(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|live/)([A-Za-z0-9_-]{6,})", url)
    if m:
        return m.group(1)
    return url.rstrip("/").split("/")[-1] or "live"


def run_live(
    channel_id: str | None = None,
    duration_minutes: float | None = None,
    live_url: str | None = None,
    goal: int | None = None,
) -> dict[str, Any]:
    cfg = load_config()
    root = project_root()
    setup_logging(resolve_path(cfg, "logs_dir", "logs"), name="speedclip_live")
    live_cfg = dict(cfg.get("live") or {})
    channel = None
    if channel_id:
        channel = get_channel(cfg, channel_id)
        if channel:
            channel = {**channel, "enabled": True}
    if not channel:
        channels = enabled_channels(cfg)
        if channel_id:
            channels = [c for c in channels if c.get("id") == channel_id]
        if not channels:
            raise RuntimeError(f"No enabled channel for LIVE (id={channel_id})")
        channel = channels[0]

    url = live_url or channel.get("live_url") or channel.get("channel_url")
    if not url:
        raise RuntimeError("No live URL configured")
    probe = probe_live_status(url)
    video_id = probe.get("id") or _video_id_from_url(url)
    clip_goal = int(goal or (cfg.get("clipping") or {}).get("keep_top") or 60)

    live_dir = (
        resolve_path(cfg, "live_dir", "data/live")
        / channel["id"]
        / f"{time.strftime('%Y%m%d_%H%M%S')}_{video_id}"
    )
    live_dir.mkdir(parents=True, exist_ok=True)

    if os.environ.get("SPEEDCLIP_FAST_LLM", "").strip() in {"1", "true", "yes"}:
        class _FastLLM:
            def __init__(self, c):
                self.cfg = c
                self.provider = "none"
                self.model = "signals-only"

            def complete(self, *a, **k):
                raise RuntimeError("SPEEDCLIP_FAST_LLM")

            def complete_json(self, *a, **k):
                raise RuntimeError("SPEEDCLIP_FAST_LLM")

            def cost_summary(self):
                return {"provider": "none", "model": "signals-only", "calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated_usd": 0.0}

        llm: Any = _FastLLM(cfg)
    else:
        llm = LLMClient(cfg)
    jobs = JobQueue(live_dir / "jobs")
    stop_event = threading.Event()
    state = {
        "pending_chunks": 0,
        "processed": 0,
        "emitted": [],
        "lagging": False,
        "use_light": False,
        "goal": clip_goal,
        "video_id": video_id,
        "source_url": url,
    }
    lock = threading.Lock()

    write_progress(
        root,
        active=True,
        stage="downloading",
        url=url,
        channel=channel["id"],
        video_id=video_id,
        goal=clip_goal,
        title=probe.get("title") or url,
        message="Live: recording in chunks, clipping as each chunk closes",
        error="",
    )

    def _refresh_progress(stage: str, message: str) -> None:
        made = len(state["emitted"])
        write_progress(
            root,
            active=True,
            stage=stage,
            url=url,
            channel=channel["id"],
            video_id=video_id,
            goal=clip_goal,
            message=message,
        )
        # made/left are derived from review folder by summarize_progress

    def on_chunk(chunk_path: Path) -> None:
        with lock:
            state["pending_chunks"] += 1
            lag = state["pending_chunks"] - state["processed"]
            max_lag = int(live_cfg.get("max_queue_lag_chunks", 2))
            if lag > max_lag:
                state["lagging"] = True
                state["use_light"] = True
                log.warning("LIVE lag detected (%s chunks behind) — switching to light whisper", lag)
            n = state["pending_chunks"]
        _refresh_progress(
            "rendering",
            f"Live chunk ready — queue {n}; created {len(state['emitted'])} of {clip_goal} so far",
        )
        jobs.enqueue(
            "live_chunk",
            {
                "chunk_path": str(chunk_path),
                "channel": channel,
                "use_light": state["use_light"],
                "source_url": url,
                "video_id": video_id,
            },
        )

    def handle_chunk(job):
        result = _process_chunk(job.payload, cfg, llm, root, live_cfg, state, lock)
        made = len(state["emitted"])
        _refresh_progress(
            "rendering",
            f"Processed {state['processed']} chunks · {made} Shorts made (goal {clip_goal})",
        )
        if made >= clip_goal:
            log.info("LIVE goal reached (%s) — stopping recorder", clip_goal)
            stop_event.set()
        return result

    max_height = int((cfg.get("capture") or {}).get("download_format") or live_cfg.get("max_height") or 1080)
    recorder_thread = threading.Thread(
        target=record_rolling_chunks,
        kwargs={
            "live_url": url,
            "out_dir": live_dir / "chunks",
            "chunk_seconds": int(live_cfg.get("chunk_seconds", 120)),
            "recorder": live_cfg.get("recorder", "auto"),
            "on_chunk": on_chunk,
            "stop_event": stop_event,
            "max_height": max_height,
        },
        daemon=True,
    )
    recorder_thread.start()
    log.info("LIVE started for %s url=%s → %s", channel.get("name"), url, live_dir)

    deadline = None
    if duration_minutes:
        deadline = time.time() + duration_minutes * 60

    try:
        while True:
            jobs.process_pending({"live_chunk": handle_chunk}, max_jobs=1)
            if len(state["emitted"]) >= clip_goal:
                log.info("LIVE clip goal reached")
                break
            if deadline and time.time() >= deadline:
                log.info("LIVE duration reached — stopping")
                break
            if not recorder_thread.is_alive() and not jobs.list_jobs("pending"):
                break
            time.sleep(0.5)
    finally:
        stop_event.set()
        recorder_thread.join(timeout=15)

    chunk_count = len(list((live_dir / "chunks").glob("chunk_*.mp4")))
    failed = chunk_count == 0 and state["processed"] == 0
    err_bits = []
    for name in ("ytdlp_ts.err.log", "ytdlp_mp4.err.log", "streamlink.err.log"):
        p = live_dir / "chunks" / name
        if p.exists():
            txt = p.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                err_bits.append(txt[-500:])
    err_msg = " | ".join(err_bits)[:900]

    summary = {
        "channel": channel.get("id"),
        "live_dir": str(live_dir),
        "video_id": video_id,
        "source_url": url,
        "processed_chunks": state["processed"],
        "clips_emitted": len(state["emitted"]),
        "clips": state["emitted"],
        "llm_cost": llm.cost_summary(),
        "lagging": state["lagging"],
        "goal": clip_goal,
        "error": err_msg if failed else "",
    }
    (live_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if failed:
        write_progress(
            root,
            active=False,
            stage="error",
            video_id=video_id,
            goal=clip_goal,
            error=err_msg or "Live capture produced no chunks (stream ended, blocked, or unavailable)",
            message="Live chunk capture failed",
        )
    else:
        write_progress(
            root,
            active=False,
            stage="done",
            message=f"Live finished — created {len(state['emitted'])} Shorts from chunks (goal {clip_goal})",
            video_id=video_id,
            goal=clip_goal,
        )
    return summary


def _process_chunk(
    payload: dict[str, Any],
    cfg: dict[str, Any],
    llm: LLMClient,
    root: Path,
    live_cfg: dict[str, Any],
    state: dict[str, Any],
    lock: threading.Lock,
) -> dict[str, Any]:
    chunk_path = Path(payload["chunk_path"])
    channel = payload["channel"]
    use_light = bool(payload.get("use_light"))
    log.info("Processing LIVE chunk %s (light=%s)", chunk_path.name, use_light)

    transcript = transcribe(
        chunk_path,
        cfg,
        cache_path=chunk_path.with_suffix(".transcript.json"),
        language=channel.get("language"),
        use_light_model=use_light,
    )
    scored = score_windows(str(chunk_path), transcript, None, cfg, channel=channel, llm=llm)
    thr = float(live_cfg.get("high_score_threshold", 0.62))
    hits = [w for w in scored if w["score"] >= thr][:3]
    if not hits:
        with lock:
            state["processed"] += 1
            state["pending_chunks"] = max(0, state["pending_chunks"] - 1)
        return {"chunk": chunk_path.name, "hits": 0}

    # Wait for moment to finish (30–60s)
    wait = float(live_cfg.get("finish_wait_min_seconds", 30))
    wait_max = float(live_cfg.get("finish_wait_max_seconds", 60))
    wait = min(wait_max, max(wait, 30))
    log.info("High-score moment found — waiting %.0fs for finish", wait)
    time.sleep(wait)

    # Re-score lightly using original hit windows + context
    ctx_before = float(live_cfg.get("context_before_seconds", 4))
    ctx_after = float(live_cfg.get("context_after_seconds", 6))
    # For LIVE we treat the chunk as the source; expand within chunk bounds
    duration = float(transcript.get("duration") or 0)
    candidates = []
    for h in hits:
        start = max(0.0, float(h["suggested_start"]) - ctx_before)
        end = min(duration, float(h["end"]) + ctx_after)
        # clamp 20–60
        if end - start < 20:
            end = min(duration, start + 20)
        if end - start > 60:
            end = start + 60
        cand = {
            **h,
            "start_time": start,
            "end_time": end,
            "viral_score": int(h["score"] * 100),
            "hook_on_screen": h.get("hook_on_screen") or "LIVE MOMENT",
            "pick_reason": h.get("reason"),
            "caption_script": channel.get("caption_script") or "roman_hinglish",
        }
        if _is_duplicate(cand, state["emitted"], float(live_cfg.get("overlap_dedupe_ratio", 0.45))):
            log.info("Skipping duplicate LIVE moment")
            continue
        candidates.append(cand)

    # Optional LLM refine on hits only
    if candidates:
        try:
            refined = select_candidates(
                [{**c, "start": c["start_time"], "end": c["end_time"], "suggested_start": c["start_time"]} for c in candidates],
                llm,
                {**cfg, "clipping": {**(cfg.get("clipping") or {}), "candidates_per_stream": len(candidates), "keep_top": len(candidates)}},
                channel=channel,
            )
            if refined:
                candidates = refined
        except Exception as e:
            log.warning("LIVE LLM refine skipped: %s", e)

    review_root = root / "output" / "review"
    emitted = []
    for i, cand in enumerate(candidates, 1):
        source_url = payload.get("source_url") or channel.get("live_url") or channel.get("channel_url") or ""
        vid = payload.get("video_id") or state.get("video_id") or chunk_path.stem
        clip_id = f"{vid}_{chunk_path.stem}_{i}_{uuid.uuid4().hex[:5]}"
        out_dir = root / "output" / "pending" / channel["id"] / "live" / clip_id
        result = render_clip(chunk_path, cand, transcript, out_dir, cfg, clip_index=i)
        packaging = generate_packaging(
            result,
            llm,
            cfg,
            channel.get("name") or channel["id"],
            channel.get("credit_line") or "",
            source_url,
        )
        meta = {
            **result,
            "clip_id": clip_id,
            "video_id": vid,
            "channel_id": channel["id"],
            "channel_name": channel.get("name"),
            "credit_line": channel.get("credit_line"),
            "source_url": source_url,
            "packaging": packaging,
            "live": True,
            "moment_type": cand.get("moment_type"),
            "risk_flags": cand.get("risk_flags") or {},
        }
        (out_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        enqueue_for_review(meta, review_root, channel["id"])
        emitted.append(
            {
                "clip_id": clip_id,
                "score": meta.get("viral_score"),
                "moment_type": meta.get("moment_type"),
                "start_time": meta.get("start_time"),
                "end_time": meta.get("end_time"),
                "risk_flags": meta.get("risk_flags"),
            }
        )
        if live_cfg.get("notify_desktop", True):
            notify(
                "Speed Clipper — new LIVE clip",
                f"{channel.get('name')}: {meta.get('hook_on_screen')} (score {meta.get('viral_score')})",
            )

    with lock:
        state["processed"] += 1
        state["pending_chunks"] = max(0, state["pending_chunks"] - 1)
        state["emitted"].extend(emitted)
    return {"chunk": chunk_path.name, "hits": len(emitted), "clips": emitted}


def _is_duplicate(cand: dict[str, Any], emitted: list[dict[str, Any]], ratio: float) -> bool:
    # emitted entries may not have times; store last cut ranges on cand history via side channel
    # Compare against previous candidates stored with start/end if present
    for prev in emitted:
        if "start_time" not in prev or "end_time" not in prev:
            continue
        a0, a1 = float(cand["start_time"]), float(cand["end_time"])
        b0, b1 = float(prev["start_time"]), float(prev["end_time"])
        inter = max(0.0, min(a1, b1) - max(a0, b0))
        if inter / max(1e-6, a1 - a0) >= ratio:
            return True
    return False
