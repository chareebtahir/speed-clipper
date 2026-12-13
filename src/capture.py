"""Detect new channel streams/VODs and download them with yt-dlp."""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config_loader import enabled_channels
from .processed_log import ProcessedLog

logger = logging.getLogger("speed_clipper")


@dataclass
class CapturedVideo:
    video_id: str
    title: str
    url: str
    channel: str
    duration: float
    path: Path


def _yt_dlp_bin() -> str:
    """Prefer the venv yt-dlp next to the active interpreter."""
    local = Path(sys.executable).with_name("yt-dlp.exe")
    if local.exists():
        return str(local)
    found = shutil.which("yt-dlp")
    if found:
        return found
    return "yt-dlp"


def _yt_dlp_json(args: list[str]) -> list[dict[str, Any]]:
    cmd = [_yt_dlp_bin(), "--dump-single-json", "--flat-playlist", "--no-warnings", *args]
    logger.info("Running: %s", " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp failed ({proc.returncode}): {proc.stderr.strip()}")

    # --flat-playlist on a channel may emit one playlist object
    text = proc.stdout.strip()
    if not text:
        return []
    data = json.loads(text)
    if isinstance(data, dict) and "entries" in data:
        return [e for e in data["entries"] if e]
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return data
    return []


def list_channel_videos(channel_url: str, lookback: int) -> list[dict[str, Any]]:
    """Return newest uploads / streams for a channel."""
    # videos + streams tabs cover VODs and live archives
    urls = [
        channel_url.rstrip("/") + "/videos",
        channel_url.rstrip("/") + "/streams",
    ]
    seen: dict[str, dict[str, Any]] = {}
    for url in urls:
        try:
            entries = _yt_dlp_json(
                [
                    "--playlist-end",
                    str(lookback),
                    url,
                ]
            )
        except Exception as e:
            logger.warning("Could not list %s: %s", url, e)
            continue
        for entry in entries:
            vid = entry.get("id") or entry.get("url")
            if not vid:
                continue
            # Normalize id if yt-dlp returns a full URL as id
            if "watch?v=" in str(vid):
                vid = str(vid).split("watch?v=")[-1].split("&")[0]
            entry = dict(entry)
            entry["id"] = vid
            if "webpage_url" not in entry and "url" in entry:
                if str(entry["url"]).startswith("http"):
                    entry["webpage_url"] = entry["url"]
                else:
                    entry["webpage_url"] = f"https://www.youtube.com/watch?v={vid}"
            elif "webpage_url" not in entry:
                entry["webpage_url"] = f"https://www.youtube.com/watch?v={vid}"
            seen[vid] = entry

    # Prefer newest first when available
    items = list(seen.values())
    items.sort(key=lambda e: e.get("timestamp") or e.get("release_timestamp") or 0, reverse=True)
    return items[:lookback]


def download_video(url: str, out_dir: Path, fmt: str = "720") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(out_dir / "%(id)s.%(ext)s")
    format_selector = (
        f"bestvideo[height<={fmt}][ext=mp4]+bestaudio[ext=m4a]/"
        f"best[height<={fmt}][ext=mp4]/best"
    )
    cmd = [
        _yt_dlp_bin(),
        "-f",
        format_selector,
        "--merge-output-format",
        "mp4",
        "-o",
        outtmpl,
        "--no-warnings",
        "--print",
        "after_move:filepath",
        "--no-progress",
        url,
    ]
    logger.info("Downloading %s", url)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Download failed: {proc.stderr.strip()}")

    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    if lines:
        path = Path(lines[-1])
        if path.exists():
            return path

    # Fallback: find newest mp4 in out_dir
    mp4s = sorted(out_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if mp4s:
        return mp4s[0]
    raise RuntimeError(f"Download finished but no file found for {url}")


def capture_new_videos(cfg: dict[str, Any]) -> list[CapturedVideo]:
    pipeline = cfg["pipeline"]
    download_cfg = cfg.get("download", {})
    lookback = int(cfg.get("lookback_videos", 5))
    min_dur = float(download_cfg.get("min_source_duration_sec", 180))
    fmt = str(download_cfg.get("format", "720"))
    out_dir = Path(pipeline["downloads_dir"])
    processed = ProcessedLog(pipeline["processed_log"])

    captured: list[CapturedVideo] = []
    for channel in enabled_channels(cfg):
        channel_name = channel["name"]
        channel_url = channel["url"]
        logger.info("Checking channel: %s (%s)", channel_name, channel_url)
        entries = list_channel_videos(channel_url, lookback=lookback)
        logger.info("Found %d recent items on %s", len(entries), channel_name)

        for entry in entries:
            video_id = entry["id"]
            title = entry.get("title") or video_id
            url = entry.get("webpage_url") or f"https://www.youtube.com/watch?v={video_id}"
            duration = float(entry.get("duration") or 0)

            if processed.contains(video_id):
                logger.info("Skip already processed: %s (%s)", title, video_id)
                continue

            # Skip Shorts / very short uploads when duration is known
            if duration and duration < min_dur:
                logger.info(
                    "Skip short source (%.0fs < %.0fs): %s",
                    duration,
                    min_dur,
                    title,
                )
                processed.mark(
                    video_id,
                    title=title,
                    channel=channel_name,
                    url=url,
                    status="skipped_short",
                )
                continue

            # Reuse existing download if present
            existing = out_dir / f"{video_id}.mp4"
            if existing.exists():
                path = existing
                logger.info("Reusing download: %s", path)
            else:
                try:
                    path = download_video(url, out_dir, fmt=fmt)
                except Exception as e:
                    logger.error("Download failed for %s: %s", video_id, e)
                    processed.mark(
                        video_id,
                        title=title,
                        channel=channel_name,
                        url=url,
                        status="download_failed",
                        error=str(e),
                    )
                    continue

            captured.append(
                CapturedVideo(
                    video_id=video_id,
                    title=title,
                    url=url,
                    channel=channel_name,
                    duration=duration,
                    path=path,
                )
            )

    logger.info("Captured %d new video(s)", len(captured))
    return captured
