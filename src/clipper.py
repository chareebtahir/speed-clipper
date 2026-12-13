"""Transcribe → highlight → cut 9:16 → burn captions → write metadata JSON."""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from .captions import burn_captions, sanitize_filename, segments_for_window, write_srt
from .capture import CapturedVideo
from .metadata import generate_clip_metadata
from .ollama_client import ensure_model
from .paths import VENDOR_ROOT
from .processed_log import ProcessedLog

logger = logging.getLogger("speed_clipper")


def _ensure_vendor_on_path() -> None:
    vendor = str(VENDOR_ROOT)
    if vendor not in sys.path:
        sys.path.insert(0, vendor)


def _clamp_highlight(
    h: dict[str, Any],
    *,
    min_dur: float,
    max_dur: float,
    source_duration: float,
) -> dict[str, Any] | None:
    start = float(h["start_time"])
    end = float(h["end_time"])
    if end <= start:
        return None

    dur = end - start
    if dur > max_dur:
        # Keep the opening hook; trim the tail
        end = start + max_dur
        dur = max_dur
    if dur < min_dur:
        # Expand symmetrically when possible
        need = min_dur - dur
        start = max(0.0, start - need / 2)
        end = start + min_dur
        if source_duration > 0 and end > source_duration:
            end = source_duration
            start = max(0.0, end - min_dur)
        dur = end - start
        if dur < min_dur * 0.8:
            return None

    out = dict(h)
    out["start_time"] = round(start, 3)
    out["end_time"] = round(end, 3)
    return out


def process_video(video: CapturedVideo, cfg: dict[str, Any]) -> list[Path]:
    """Produce pending clips + metadata for one source video. Returns metadata paths."""
    _ensure_vendor_on_path()

    clipping = cfg.get("clipping", {})
    ollama = cfg.get("ollama", {})
    pipeline = cfg["pipeline"]

    num_clips = int(clipping.get("num_clips", 5))
    min_dur = float(clipping.get("min_duration_sec", 20))
    max_dur = float(clipping.get("max_duration_sec", 60))
    aspect = str(clipping.get("aspect_ratio", "9:16"))
    whisper_model = str(clipping.get("whisper_model", "base"))
    whisper_device = str(clipping.get("whisper_device", "cpu"))
    language = clipping.get("language") or None
    model = str(ollama.get("model", "llama3.1:8b"))
    base_url = str(ollama.get("base_url", "http://127.0.0.1:11434"))
    pending_dir = Path(pipeline["pending_dir"])
    pending_dir.mkdir(parents=True, exist_ok=True)

    # Point vendor local mode at our downloads + Ollama settings
    os.environ["LLM_PROVIDER"] = "ollama"
    os.environ["OLLAMA_MODEL"] = model
    os.environ["OLLAMA_BASE_URL"] = base_url
    os.environ["LOCAL_WHISPER_MODEL"] = whisper_model
    os.environ["LOCAL_WHISPER_DEVICE"] = whisper_device
    os.environ["LOCAL_OUTPUT_DIR"] = str(Path(pipeline["downloads_dir"]))

    ensure_model(model, base_url=base_url)

    from shorts_generator.highlights import get_highlights
    from shorts_generator.local.clipper import crop_clip_local
    from shorts_generator.local.llm import call_local_llm
    from shorts_generator.local.transcriber import transcribe_local

    logger.info("Transcribing %s …", video.path.name)
    transcript = transcribe_local(str(video.path), language=language)
    if not transcript.get("segments"):
        raise RuntimeError(f"No speech segments found in {video.video_id}")

    source_duration = float(transcript.get("duration") or video.duration or 0)
    logger.info("Finding highlights with Ollama model %s …", model)
    result = get_highlights(transcript, num_clips=num_clips, llm_fn=call_local_llm)
    candidates = result.get("highlights") or []
    if not candidates:
        raise RuntimeError(f"No highlights returned for {video.video_id}")

    top = sorted(candidates, key=lambda h: int(h.get("score", 0)), reverse=True)
    clamped: list[dict[str, Any]] = []
    for h in top:
        fixed = _clamp_highlight(h, min_dur=min_dur, max_dur=max_dur, source_duration=source_duration)
        if fixed:
            clamped.append(fixed)
        if len(clamped) >= num_clips:
            break

    if not clamped:
        raise RuntimeError(f"All highlights failed duration clamp for {video.video_id}")

    work_dir = Path(pipeline["downloads_dir"]) / f"_work_{video.video_id}"
    work_dir.mkdir(parents=True, exist_ok=True)

    meta_paths: list[Path] = []
    clip_names: list[str] = []

    for i, h in enumerate(clamped, 1):
        slug = sanitize_filename(h.get("title") or f"clip_{i}")
        base_name = f"{video.video_id}_{i:02d}_{slug}"
        raw_path = work_dir / f"{base_name}_raw.mp4"
        captioned_path = pending_dir / f"{base_name}.mp4"
        srt_path = work_dir / f"{base_name}.srt"
        meta_path = pending_dir / f"{base_name}.json"

        logger.info(
            "Cutting clip %d/%d: %.1f→%.1f %s",
            i,
            len(clamped),
            h["start_time"],
            h["end_time"],
            h.get("title"),
        )
        crop_clip_local(
            str(video.path),
            float(h["start_time"]),
            float(h["end_time"]),
            aspect,
            str(raw_path),
        )

        segs = segments_for_window(transcript, float(h["start_time"]), float(h["end_time"]))
        write_srt(segs, srt_path)
        try:
            burn_captions(raw_path, srt_path, captioned_path)
        except Exception as e:
            logger.warning("Caption burn failed (%s); copying raw clip instead", e)
            captioned_path.write_bytes(raw_path.read_bytes())

        packaging = generate_clip_metadata(
            channel_name=video.channel,
            source_title=video.title,
            highlight=h,
            model=model,
            base_url=base_url,
        )
        meta = {
            "source_video_id": video.video_id,
            "source_title": video.title,
            "source_url": video.url,
            "channel": video.channel,
            "clip_file": captioned_path.name,
            "start_time": h["start_time"],
            "end_time": h["end_time"],
            "duration_sec": round(float(h["end_time"]) - float(h["start_time"]), 2),
            "score": h.get("score"),
            "hook_sentence": h.get("hook_sentence"),
            "virality_reason": h.get("virality_reason"),
            "title": packaging["title"],
            "description": packaging["description"],
            "tags": packaging["tags"],
            "status": "pending",
        }
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        meta_paths.append(meta_path)
        clip_names.append(captioned_path.name)
        logger.info("Wrote %s + %s", captioned_path.name, meta_path.name)

        if raw_path.exists():
            raw_path.unlink(missing_ok=True)

    processed = ProcessedLog(pipeline["processed_log"])
    processed.mark(
        video.video_id,
        title=video.title,
        channel=video.channel,
        url=video.url,
        status="clipped",
        clips=clip_names,
    )
    return meta_paths


def clip_all(videos: list[CapturedVideo], cfg: dict[str, Any]) -> list[Path]:
    all_meta: list[Path] = []
    for video in videos:
        try:
            all_meta.extend(process_video(video, cfg))
        except Exception as e:
            logger.exception("Clipping failed for %s: %s", video.video_id, e)
            ProcessedLog(cfg["pipeline"]["processed_log"]).mark(
                video.video_id,
                title=video.title,
                channel=video.channel,
                url=video.url,
                status="clip_failed",
                error=str(e),
            )
    return all_meta
