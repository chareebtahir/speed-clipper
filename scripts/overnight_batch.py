"""Overnight HD Shorts factory — download→clip interleaved until target.

Usage:
  python scripts/overnight_batch.py --target 100 --max-videos 12 --workers 1
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.capture import (  # noqa: E402
    capture_new_for_channel,
    download_video,
    list_channel_entries,
    load_processed,
    save_processed,
)
from speedclip.config import enabled_channels, get_channel, load_config, project_root, resolve_path  # noqa: E402
from speedclip.hub.progress import write_progress  # noqa: E402
from speedclip.llm import LLMClient  # noqa: E402
from speedclip.logging_setup import setup_logging  # noqa: E402
from speedclip.pipeline import clip_one_video  # noqa: E402

log = logging.getLogger("speedclip.overnight")


def _push_progress(root: Path, channel_id: str, made: int, target: int, note: str = "") -> None:
    write_progress(
        root,
        active=True,
        stage="rendering",
        channel=channel_id,
        goal=target,
        made=made,
        message=note or f"Clipping {channel_id} (no AI) — {made}/{target} Shorts",
        error="",
    )


def _count_review_clips(root: Path) -> int:
    """Count Shorts in review + approved (auto-approve moves them)."""
    n = 0
    for bucket in ("review", "approved"):
        base = root / "output" / bucket
        if not base.exists():
            continue
        n += sum(1 for _ in base.glob("*/*/meta.json"))
    return n


def _ids_from_output(root: Path, channel_id: str) -> set[str]:
    """Any video_id that already produced Shorts (review/approved/rejected/uploaded)."""
    ids: set[str] = set()
    for bucket in ("review", "approved", "rejected", "uploaded", "pending"):
        base = root / "output" / bucket / channel_id
        if not base.exists():
            continue
        for meta in base.glob("*/meta.json"):
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
                vid = str(data.get("video_id") or "").strip()
                if vid:
                    ids.add(vid)
                    continue
            except Exception:
                pass
            name = meta.parent.name
            # folder names like jJ-zWCw85qA_01_abcd12
            vid = name.rsplit("_", 2)[0] if "_" in name else name
            if vid:
                ids.add(vid)
    return ids


def _done_video_ids(root: Path, channel_id: str, processed: dict[str, Any] | None = None) -> set[str]:
    """Videos we must never clip again."""
    done = _ids_from_output(root, channel_id)
    if processed:
        for vid, meta in (processed.get("videos") or {}).items():
            if meta.get("channel_id") not in (None, channel_id):
                continue
            if str(meta.get("status") or "") in {"clipped", "skipped_old", "done"}:
                done.add(vid)
    from speedclip.dedupe import clipped_videos

    for vid, row in clipped_videos(root).items():
        if (row or {}).get("channel_id") in ("", None, channel_id):
            done.add(vid)
    return done


def _mark_clipped(processed_path: Path, processed: dict[str, Any], payload: dict) -> None:
    vid = str(payload.get("video_id") or "")
    if not vid:
        return
    processed.setdefault("videos", {})[vid] = {
        **(processed.get("videos") or {}).get(vid, {}),
        "status": "clipped",
        "channel_id": payload.get("channel_id"),
        "title": payload.get("title") or (processed.get("videos") or {}).get(vid, {}).get("title"),
        "path": payload.get("video_path"),
    }
    save_processed(processed_path, processed)


def _existing_raw_jobs(
    root: Path,
    channel: dict,
    limit: int,
    skip_ids: set[str] | None = None,
    allow_ids: set[str] | None = None,
) -> list[dict]:
    """Ready raw mp4s. If allow_ids is set, only those (recent channel uploads)."""
    raw = root / "data" / "channels" / channel["id"] / "raw"
    jobs: list[dict] = []
    skip_ids = skip_ids or set()
    if not raw.exists():
        return jobs
    for vid_dir in sorted(raw.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not vid_dir.is_dir() or vid_dir.name == "sample_local":
            continue
        if vid_dir.name in skip_ids:
            continue
        if allow_ids is not None and vid_dir.name not in allow_ids:
            continue
        mp4s = [p for p in vid_dir.glob("*.mp4") if ".part" not in p.name]
        if not mp4s:
            continue
        chat = list(vid_dir.glob("*live_chat*"))
        jobs.append(
            {
                "video_id": vid_dir.name,
                "video_path": str(mp4s[0]),
                "chat_path": str(chat[0]) if chat else None,
                "channel_id": channel["id"],
                "channel_name": channel.get("name"),
                "credit_line": channel.get("credit_line", ""),
                "url": f"https://www.youtube.com/watch?v={vid_dir.name}",
                "title": vid_dir.name,
            }
        )
        if len(jobs) >= limit:
            break
    return jobs


def _install_fast_packaging() -> None:
    import speedclip.package.metadata as meta_mod
    import speedclip.pipeline as pipe_mod

    def _fast_pack(candidate, llm, cfg, channel_name, credit_line, source_url):
        hook = candidate.get("hook_on_screen") or "WATCH THIS"
        titles = [
            str(hook)[:60],
            f"{channel_name}: {candidate.get('moment_type', 'moment')}"[:60],
            f"{channel_name} Shorts clip"[:60],
        ]
        desc = f"{hook}\n\n{credit_line}\nSource: {source_url}"
        tags = ["shorts", channel_name.replace(" ", ""), "highlights", "viral", "clip"]
        return {
            "title_options": titles,
            "description": desc,
            "tags": tags,
            "platforms": {
                "youtube_shorts": {"title": titles[0], "description": desc, "tags": tags},
                "instagram": {"caption": hook, "hashtags": tags},
                "tiktok": {"caption": hook, "hashtags": tags},
                "facebook": {"caption": hook, "hashtags": tags},
            },
            "selected_title_index": 0,
        }

    meta_mod.generate_packaging = _fast_pack  # type: ignore
    pipe_mod.generate_packaging = _fast_pack  # type: ignore  # pipeline imported the name already


class _FastLLM:
    """Signal-only mode — avoid multi-minute Ollama JSON calls during mass render."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.provider = "none"
        self.model = "signals-only"

    def complete(self, *args, **kwargs):
        raise RuntimeError("SPEEDCLIP_FAST_LLM")

    def complete_json(self, *args, **kwargs):
        raise RuntimeError("SPEEDCLIP_FAST_LLM")

    def cost_summary(self) -> dict:
        return {
            "provider": "none",
            "model": "signals-only",
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "estimated_usd": 0.0,
        }


def _clip(payload: dict, cfg: dict, root: Path) -> dict:
    t0 = time.time()
    log.info("CLIP START %s", payload.get("video_id"))
    if os.environ.get("SPEEDCLIP_FAST_LLM", "").strip() in {"1", "true", "yes"}:
        llm: Any = _FastLLM(cfg)
        log.info("FAST_LLM: signal-score ranking only (no Ollama)")
    else:
        llm = LLMClient(cfg)
    out = clip_one_video(payload, cfg, llm, root)
    out["elapsed_s"] = round(time.time() - t0, 1)
    log.info(
        "CLIP DONE %s clips=%d elapsed=%.1fs",
        payload.get("video_id"),
        len(out.get("clips") or []),
        out["elapsed_s"],
    )
    return out


def _made(root: Path, start: int) -> int:
    return _count_review_clips(root) - start


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=100)
    ap.add_argument("--max-videos", type=int, default=12)
    ap.add_argument("--channel", default="ishowspeed")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--skip-capture", action="store_true")
    ap.add_argument("--skip-llm-packaging", action="store_true")
    args = ap.parse_args()

    try:
        import psutil

        psutil.Process().nice(psutil.HIGH_PRIORITY_CLASS)
    except Exception:
        pass

    cores = os.cpu_count() or 4
    os.environ.setdefault("OMP_NUM_THREADS", str(max(2, cores - 1)))
    os.environ.setdefault("OPENBLAS_NUM_THREADS", os.environ["OMP_NUM_THREADS"])
    # Overnight volume: skip MediaPipe face tracking + slow Ollama ranking
    os.environ.setdefault("SPEEDCLIP_FAST_REFRAME", "1")
    os.environ.setdefault("SPEEDCLIP_FAST_LLM", "1")
    os.environ.setdefault("SPEEDCLIP_AUTO_APPROVE", "1")

    cfg = load_config()
    root = project_root()
    from speedclip.learn.analytics import apply_learned_weights
    from speedclip.learn.local_bias import update_local_bias

    cfg = apply_learned_weights(cfg, root / "data" / "learning")
    update_local_bias(root)
    setup_logging(resolve_path(cfg, "logs_dir", "logs"))
    cfg["dry_run"] = True

    channel = get_channel(cfg, args.channel)
    if not channel:
        raise SystemExit(f"Unknown channel {args.channel}")
    # Force-enable for explicit overnight runs
    channel = {**channel, "enabled": True}

    ch_dir = resolve_path(cfg, "data_dir", "data") / "channels" / channel["id"]
    processed_path = root / (cfg.get("paths") or {}).get("processed_log", "data/processed.json")
    start_count = _count_review_clips(root)
    log.info(
        "Overnight batch start | review=%d target=%d max_videos=%d",
        start_count,
        args.target,
        args.max_videos,
    )

    if args.skip_llm_packaging:
        _install_fast_packaging()

    results: list[dict] = []
    errors: list[dict] = []
    processed = load_processed(processed_path)
    clipped_ids = _done_video_ids(root, channel["id"], processed)
    log.info(
        "Never-repeat: skipping %d already-clipped video(s): %s",
        len(clipped_ids),
        sorted(clipped_ids),
    )

    lookback = int((cfg.get("capture") or {}).get("lookback_videos", 12))
    fmt = str((cfg.get("capture") or {}).get("download_format", "1080"))
    download_chat = bool((cfg.get("capture") or {}).get("download_chat", False))
    skip_live = bool((cfg.get("capture") or {}).get("skip_live", True))

    entries: list[dict] = []
    if not args.skip_capture:
        try:
            entries = list_channel_entries(channel["channel_url"], lookback=lookback)
            log.info(
                "Channel newest %d: %s",
                len(entries),
                [(e.get("id"), (e.get("title") or "")[:50]) for e in entries[:8]],
            )
        except Exception as e:
            log.exception("Could not list channel: %s", e)
            entries = []

    recent_ids = {e["id"] for e in entries if e.get("id")}
    used = 0

    # 1) NEW FIRST — download + clip newest channel uploads we have not done
    if not args.skip_capture and _made(root, start_count) < args.target:
        for e in entries:
            if _made(root, start_count) >= args.target:
                break
            if used >= args.max_videos:
                break
            vid = e["id"]
            if vid in clipped_ids:
                log.info("Skip already done %s", vid)
                continue
            if skip_live and e.get("live_status") in {"is_live", "is_upcoming"}:
                log.info("Skip live/upcoming %s", vid)
                continue
            # Prefer long VODs — short trailers yield almost no Shorts
            dur = e.get("duration")
            try:
                dur_f = float(dur) if dur is not None else 0.0
            except (TypeError, ValueError):
                dur_f = 0.0
            if dur_f and dur_f < 120:
                log.info("Skip short (%ss) %s | %s", int(dur_f), vid, (e.get("title") or "")[:50])
                continue

            dest = ch_dir / "raw" / vid
            ready = [p for p in dest.glob("*.mp4") if ".part" not in p.name] if dest.exists() else []
            try:
                if ready:
                    log.info("NEW (already on disk) %s | %s", vid, e.get("title"))
                    payload = {
                        "video_id": vid,
                        "video_path": str(ready[0]),
                        "chat_path": None,
                        "channel_id": channel["id"],
                        "channel_name": channel.get("name"),
                        "credit_line": channel.get("credit_line", ""),
                        "url": e["url"],
                        "title": e.get("title"),
                    }
                else:
                    log.info("DOWNLOAD NEW %s | %s", vid, e.get("title"))
                    payload = download_video(e["url"], dest, fmt=fmt, download_chat=download_chat)
                    payload["channel_id"] = channel["id"]
                    payload["channel_name"] = channel.get("name")
                    payload["credit_line"] = channel.get("credit_line", "")
                    payload["title"] = e.get("title")
                    processed.setdefault("videos", {})[vid] = {
                        "status": "downloaded",
                        "channel_id": channel["id"],
                        "title": e.get("title"),
                        "path": payload["video_path"],
                    }
                    save_processed(processed_path, processed)
                results.append(_clip(payload, cfg, root))
                _mark_clipped(processed_path, processed, payload)
                clipped_ids.add(vid)
                used += 1
            except Exception as ex:
                log.exception("Download/clip failed for %s", vid)
                errors.append({"video_id": vid, "error": str(ex)})
            made_n = _made(root, start_count)
            log.info("Progress +%d / %d", made_n, args.target)
            _push_progress(root, channel["id"], made_n, args.target)

    # 2) Only clip leftover raw if it is still in the newest channel list and not done
    if recent_ids and _made(root, start_count) < args.target and used < args.max_videos:
        for payload in _existing_raw_jobs(
            root,
            channel,
            args.max_videos - used,
            skip_ids=clipped_ids,
            allow_ids=recent_ids,
        ):
            if _made(root, start_count) >= args.target:
                break
            if payload["video_id"] in clipped_ids:
                continue
            try:
                log.info("CLIP recent raw %s", payload["video_id"])
                results.append(_clip(payload, cfg, root))
                _mark_clipped(processed_path, processed, payload)
                clipped_ids.add(payload["video_id"])
                used += 1
            except Exception as e:
                log.exception("Failed existing %s", payload["video_id"])
                errors.append({"video_id": payload["video_id"], "error": str(e)})
            made_n = _made(root, start_count)
            log.info("Progress +%d / %d", made_n, args.target)
            _push_progress(root, channel["id"], made_n, args.target)

    end_count = _count_review_clips(root)
    summary = {
        "started_review_clips": start_count,
        "ended_review_clips": end_count,
        "made": end_count - start_count,
        "target": args.target,
        "videos": [
            {
                "video_id": r.get("video_id"),
                "clips": len(r.get("clips") or []),
                "elapsed_s": r.get("elapsed_s"),
            }
            for r in results
        ],
        "errors": errors,
    }
    out_path = root / "output" / "overnight_summary.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    log.info("Overnight batch finished: %s", summary)
    print(json.dumps(summary, indent=2))
    return 0 if end_count - start_count > 0 or not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
