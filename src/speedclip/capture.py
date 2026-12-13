"""Detect new channel videos/VODs and download with yt-dlp (+ chat when available)."""
from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any

from .util import yt_dlp_cmd

log = logging.getLogger("speedclip.capture")


def load_processed(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"videos": {}}


def save_processed(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def list_channel_entries(channel_url: str, lookback: int = 5) -> list[dict[str, Any]]:
    """Return recent uploads + streams via yt-dlp flat playlist."""
    base = channel_url.rstrip("/")
    # Prefer both tabs so VODs and live archives are covered
    urls = [base]
    if not base.endswith("/videos") and not base.endswith("/streams"):
        urls = [base + "/videos", base + "/streams"]

    seen: dict[str, dict[str, Any]] = {}
    for url in urls:
        cmd = [
            *yt_dlp_cmd(),
            "--flat-playlist",
            "--dump-single-json",
            "--playlist-end",
            str(lookback),
            url,
        ]
        log.info("Listing channel: %s", url)
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
        )
        if proc.returncode != 0:
            log.warning("yt-dlp list failed for %s: %s", url, (proc.stderr or "")[-400:])
            continue
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            continue
        for e in data.get("entries") or []:
            if not e:
                continue
            vid = e.get("id") or e.get("url")
            if not vid:
                continue
            if "watch?v=" in str(vid):
                vid = str(vid).split("watch?v=")[-1].split("&")[0]
            seen[vid] = {
                "id": vid,
                "title": e.get("title") or "",
                "url": e.get("url")
                if str(e.get("url") or "").startswith("http")
                else f"https://www.youtube.com/watch?v={vid}",
                "duration": e.get("duration"),
                "live_status": e.get("live_status"),
                "timestamp": e.get("timestamp") or e.get("release_timestamp") or 0,
            }
    out = list(seen.values())
    out.sort(key=lambda x: x.get("timestamp") or 0, reverse=True)
    return out[:lookback]


def download_video(
    url: str,
    out_dir: Path,
    fmt: str = "720",
    download_chat: bool = True,
) -> dict[str, Any]:
    """Download video (+ live chat replay JSON if available)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ytdlp = yt_dlp_cmd()
    template = str(out_dir / "%(id)s.%(ext)s")
    # Prefer progressive mp4 when available; fall back to HLS (bv*+ba) which
    # YouTube often returns when no JS runtime / only m3u8 formats exist.
    format_selector = (
        f"bestvideo[height<={fmt}][ext=mp4]+bestaudio[ext=m4a]/"
        f"bv*[height<={fmt}]+ba/best[height<={fmt}][ext=mp4]/b"
    )

    if download_chat:
        # Chat-only pass — ignore failures (many VODs have no replay)
        chat_cmd = [
            *ytdlp,
            "--write-subs",
            "--sub-langs",
            "live_chat",
            "--skip-download",
            "-o",
            str(out_dir / "%(id)s"),
            "--no-playlist",
            url,
        ]
        log.info("Attempting live chat download for %s", url)
        subprocess.run(
            chat_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
        )

    cmd = [
        *ytdlp,
        "-f",
        format_selector,
        "--merge-output-format",
        "mp4",
        "-o",
        template,
        "--write-info-json",
        "--no-playlist",
        url,
    ]
    log.info("Downloading video %s", url)
    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
    )
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp download failed: {(proc.stderr or '')[-1200:]}")

    # Locate mp4 + info json
    mp4s = sorted(out_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not mp4s:
        raise RuntimeError(f"No mp4 downloaded into {out_dir}")
    video_path = mp4s[0]
    video_id = video_path.stem
    info_path = out_dir / f"{video_id}.info.json"
    chat_paths = list(out_dir.glob(f"{video_id}*.live_chat.json")) + list(
        out_dir.glob(f"{video_id}*live_chat*")
    )
    return {
        "video_id": video_id,
        "video_path": str(video_path),
        "info_path": str(info_path) if info_path.exists() else None,
        "chat_path": str(chat_paths[0]) if chat_paths else None,
        "url": url,
    }


def capture_new_for_channel(
    channel: dict[str, Any],
    cfg: dict[str, Any],
    channel_data_dir: Path,
    processed_path: Path,
    max_downloads: int | None = None,
) -> list[dict[str, Any]]:
    """Find unprocessed videos, download them, mark processed."""
    processed = load_processed(processed_path)
    lookback = int((cfg.get("capture") or {}).get("lookback_videos", 5))
    skip_live = bool((cfg.get("capture") or {}).get("skip_live", True))
    fmt = str((cfg.get("capture") or {}).get("download_format", "720"))
    download_chat = bool((cfg.get("capture") or {}).get("download_chat", True))
    if max_downloads is not None:
        lookback = min(lookback, max(1, max_downloads))

    entries = list_channel_entries(channel["channel_url"], lookback=lookback)
    downloads: list[dict[str, Any]] = []
    for e in entries:
        if max_downloads is not None and len(downloads) >= max_downloads:
            break
        vid = e["id"]
        if vid in processed.get("videos", {}):
            log.info("Skip already processed %s", vid)
            continue
        if skip_live and e.get("live_status") in {"is_live", "is_upcoming"}:
            log.info("Skip live/upcoming %s", vid)
            continue
        dest = channel_data_dir / "raw" / vid
        result = download_video(e["url"], dest, fmt=fmt, download_chat=download_chat)
        result["channel_id"] = channel["id"]
        result["channel_name"] = channel.get("name")
        result["credit_line"] = channel.get("credit_line", "")
        result["title"] = e.get("title")
        downloads.append(result)
        processed.setdefault("videos", {})[vid] = {
            "status": "downloaded",
            "channel_id": channel["id"],
            "title": e.get("title"),
            "path": result["video_path"],
        }
        save_processed(processed_path, processed)
    return downloads
