"""Download one YouTube URL and clip it into output/review (DRY_RUN).

Livestreams are recorded in rolling chunks and clipped as each chunk closes.
Raw capture under data/ is deleted after retention.raw_max_age_hours (default 48h).

Usage:
  python scripts/clip_one_url.py https://www.youtube.com/watch?v=... --channel duckybhai --live
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.capture import download_video  # noqa: E402
from speedclip.config import get_channel, load_config, project_root  # noqa: E402
from speedclip.hub.progress import write_progress  # noqa: E402
from speedclip.live import probe_live_status, run_live  # noqa: E402
from speedclip.llm import LLMClient  # noqa: E402
from speedclip.logging_setup import setup_logging  # noqa: E402
from speedclip.pipeline import clip_one_video  # noqa: E402
from speedclip.retention import cleanup_raw  # noqa: E402

log = logging.getLogger("speedclip.clip_one")


class _FastLLM:
    """Signal-only mode — skip multi-minute Ollama JSON calls."""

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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--channel", default="ishowspeed")
    ap.add_argument("--skip-download", action="store_true")
    ap.add_argument("--download-only", action="store_true")
    ap.add_argument("--fmt", default=None, help="Max height e.g. 720/1080")
    ap.add_argument("--keep-top", type=int, default=None, help="Max clips to export from this video")
    ap.add_argument("--min-score", type=int, default=None, help="Lower viral-score floor for this run")
    ap.add_argument("--candidates", type=int, default=None, help="Candidate windows before ranking")
    ap.add_argument(
        "--live",
        action="store_true",
        help="Force chunked livestream mode (record→clip per chunk)",
    )
    ap.add_argument(
        "--vod",
        action="store_true",
        help="Force full-file VOD download (disable auto live detection)",
    )
    ap.add_argument("--minutes", type=float, default=None, help="Stop live mode after N minutes")
    args = ap.parse_args()

    os.environ.setdefault("SPEEDCLIP_FAST_REFRAME", "1")
    os.environ.setdefault("SPEEDCLIP_FAST_LLM", "1")
    os.environ.setdefault("DRY_RUN", "true")

    cfg = load_config()
    cfg["dry_run"] = True
    clip_cfg = dict(cfg.get("clipping") or {})
    if args.keep_top is not None:
        clip_cfg["keep_top"] = int(args.keep_top)
    if args.min_score is not None:
        clip_cfg["min_viral_score"] = int(args.min_score)
    if args.candidates is not None:
        clip_cfg["candidates_per_stream"] = int(args.candidates)
    cfg["clipping"] = clip_cfg
    cap = dict(cfg.get("capture") or {})
    if args.fmt:
        cap["download_format"] = str(args.fmt)
    cfg["capture"] = cap
    root = project_root()
    setup_logging(root / "logs")

    # Always sweep old raw/live capture (keeps review/approved clips)
    retain_h = float((cfg.get("retention") or {}).get("raw_max_age_hours") or 48)
    try:
        cleanup_raw(root, max_age_hours=retain_h)
    except Exception as exc:  # noqa: BLE001
        log.warning("retention cleanup skipped: %s", exc)

    channel = get_channel(cfg, args.channel)
    if not channel:
        raise SystemExit(f"Unknown channel {args.channel}")
    channel = {**channel, "enabled": True}

    probe = {} if args.vod else probe_live_status(args.url)
    live_status = str(probe.get("live_status") or "")
    use_live = bool(args.live) or (not args.vod and live_status in {"is_live", "is_upcoming"})
    # Watch URLs that are currently streaming also often report is_live
    if not args.vod and not args.live and "/live" in args.url.lower():
        use_live = True

    goal = int((cfg.get("clipping") or {}).get("keep_top") or 20)

    if use_live:
        log.info("LIVE chunk mode for %s (status=%s)", args.url, live_status or "forced")
        summary = run_live(
            channel_id=channel["id"],
            duration_minutes=args.minutes,
            live_url=args.url,
            goal=goal,
        )
        print(json.dumps(summary, indent=2, default=str))
        return 0

    # Extract video id from URL
    vid = probe.get("id") or args.url.split("v=")[-1].split("&")[0].split("/")[-1]
    from speedclip.dedupe import force_reclip, is_video_clipped

    if is_video_clipped(root, vid) and not force_reclip():
        msg = f"Skipped — {vid} was already clipped before (no duplicate Shorts made)"
        log.info(msg)
        write_progress(root, active=False, stage="done", url=args.url, video_id=vid, message=msg, error="")
        print(json.dumps({"status": "skipped", "reason": "already_clipped", "video_id": vid}))
        return 0
    out_dir = root / "data" / "channels" / channel["id"] / "raw" / vid
    out_dir.mkdir(parents=True, exist_ok=True)
    write_progress(
        root,
        active=True,
        stage="queued",
        url=args.url,
        channel=channel["id"],
        video_id=vid,
        goal=goal,
        message=f"Starting {channel.get('name') or channel['id']} VOD clip job",
        error="",
    )

    mp4s = [p for p in out_dir.glob("*.mp4") if not p.name.endswith(".part")]
    if args.skip_download and not mp4s:
        write_progress(root, active=False, stage="error", error=f"No mp4 in {out_dir}")
        raise SystemExit(f"No mp4 in {out_dir}")

    try:
        if not mp4s:
            fmt = args.fmt or str((cfg.get("capture") or {}).get("download_format", "720"))
            log.info("Downloading %s → %s (fmt=%s)", args.url, out_dir, fmt)
            write_progress(
                root,
                stage="downloading",
                message=f"Downloading VOD in {fmt}p…",
            )
            info = download_video(args.url, out_dir, fmt=fmt, download_chat=False)
            video_path = Path(info["video_path"])
            chat_path = info.get("chat_path")
            video_id = info["video_id"]
            write_progress(root, stage="downloaded", video_id=video_id, message="Download finished")
        else:
            video_path = sorted(mp4s, key=lambda p: p.stat().st_mtime, reverse=True)[0]
            video_id = video_path.stem
            chats = list(out_dir.glob("*live_chat*"))
            chat_path = str(chats[0]) if chats else None
            log.info("Using existing %s", video_path)
            write_progress(root, stage="downloaded", video_id=video_id, message=f"Using existing file {video_path.name}")

        if args.download_only:
            write_progress(root, active=False, stage="done", message="Download-only complete")
            print(json.dumps({"status": "downloaded", "video_id": video_id, "video_path": str(video_path)}))
            return 0

        if os.environ.get("SPEEDCLIP_FAST_LLM", "").strip() in {"1", "true", "yes"}:
            llm: LLMClient | _FastLLM = _FastLLM(cfg)
            log.info("FAST_LLM: signal-score ranking only")
        else:
            llm = LLMClient(cfg)
        payload = {
            "video_id": video_id,
            "video_path": str(video_path),
            "chat_path": chat_path,
            "channel_id": channel["id"],
            "channel_name": channel.get("name"),
            "credit_line": channel.get("credit_line", ""),
            "url": args.url,
            "language": channel.get("language"),
            "caption_script": channel.get("caption_script"),
        }
        write_progress(
            root,
            stage="scoring",
            video_id=video_id,
            message=f"Finding moments — aiming for up to {goal} Shorts",
        )
        result = clip_one_video(payload, cfg, llm, root)  # type: ignore[arg-type]
        print(json.dumps(result, indent=2, default=str))

        clips = result.get("clips") or []
        if result.get("skipped") == "already_clipped":
            write_progress(
                root,
                active=False,
                stage="done",
                message=f"Skipped — {video_id} was already clipped before (no duplicate Shorts made)",
            )
            return 0
        write_progress(
            root,
            active=False,
            stage="done",
            message=f"Finished — created {len(clips)} Shorts (goal was {goal})",
        )
        if clips:
            first = clips[0]
            path = first.get("path") or first.get("clip_path") or first.get("out_path")
            if not path:
                review = root / "output" / "review" / channel["id"]
                metas = sorted(review.glob(f"{video_id}_*/meta.json"), key=lambda p: p.stat().st_mtime)
                if metas:
                    path = str(metas[0].parent)
            print(f"FIRST_CLIP={path}")
        return 0
    except Exception as exc:
        write_progress(root, active=False, stage="error", error=str(exc), message="Job failed")
        raise


if __name__ == "__main__":
    raise SystemExit(main())
