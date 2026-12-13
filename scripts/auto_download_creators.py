"""Auto-download high-engagement videos (+ viral Shorts context) for configured creators.

Saves:
  data/channels/<id>/raw/<video_id>/     — long VODs for clipping
  data/context_shorts/<id>/              — top Shorts metadata + optional mp4 refs
  data/context_shorts/catalog.json       — ranked engagement catalog

Usage:
  python scripts/auto_download_creators.py --per-channel 3 --shorts 8 --clip
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.capture import download_video  # noqa: E402
from speedclip.config import enabled_channels, load_config, project_root  # noqa: E402
from speedclip.hub.progress import write_progress  # noqa: E402
from speedclip.logging_setup import setup_logging  # noqa: E402
from speedclip.util import yt_dlp_cmd  # noqa: E402

log = logging.getLogger("speedclip.auto_dl")


def _yt_list(url: str, limit: int) -> list[dict[str, Any]]:
    cmd = [
        *yt_dlp_cmd(),
        "--flat-playlist",
        "--playlist-end",
        str(limit),
        "--print",
        "%(id)s\t%(view_count)s\t%(title)s\t%(duration)s\t%(webpage_url)s",
        "--no-warnings",
        url,
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    rows: list[dict[str, Any]] = []
    for line in (proc.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) < 4 or not parts[0] or parts[0] == "NA":
            continue
        try:
            views = int(float(parts[1])) if parts[1] not in {"", "NA", "None"} else 0
        except ValueError:
            views = 0
        try:
            dur = float(parts[3]) if parts[3] not in {"", "NA", "None"} else 0.0
        except ValueError:
            dur = 0.0
        rows.append(
            {
                "id": parts[0],
                "view_count": views,
                "title": parts[2],
                "duration": dur,
                "url": parts[4] if len(parts) > 4 else f"https://www.youtube.com/watch?v={parts[0]}",
            }
        )
    rows.sort(key=lambda r: r["view_count"], reverse=True)
    return rows


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def harvest_shorts_context(channel: dict[str, Any], limit: int, download_refs: bool) -> list[dict[str, Any]]:
    shorts_url = channel.get("shorts_url") or channel["channel_url"].replace("/videos", "/shorts")
    rows = _yt_list(shorts_url, max(limit * 2, 12))[:limit]
    out_dir = project_root() / "data" / "context_shorts" / channel["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = []
    for i, row in enumerate(rows, 1):
        item = {
            **row,
            "channel_id": channel["id"],
            "channel_name": channel.get("name"),
            "rank": i,
            "engagement_hint": "high" if row["view_count"] >= 1_000_000 else "mid",
        }
        catalog.append(item)
        _save_json(out_dir / f"{row['id']}.json", item)
        if download_refs:
            dest = out_dir / f"{row['id']}.mp4"
            if not dest.exists():
                log.info("Context Short %s (%s views)", row["id"], f"{row['view_count']:,}")
                cmd = [
                    *yt_dlp_cmd(),
                    "-f",
                    "mp4/best",
                    "--no-playlist",
                    "-o",
                    str(dest),
                    row["url"],
                ]
                subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
    _save_json(out_dir / "_index.json", {"channel": channel["id"], "shorts": catalog})
    return catalog


def pick_long_videos(channel: dict[str, Any], limit: int, min_seconds: float = 180.0) -> list[dict[str, Any]]:
    rows = _yt_list(channel["channel_url"], max(limit * 3, 10))
    # Prefer longer VODs for clipping; fall back to whatever ranked highest
    long = [r for r in rows if r["duration"] >= min_seconds]
    shortish = [r for r in rows if r["duration"] < min_seconds]
    picked = (long or rows)[:limit]
    if len(picked) < limit:
        for r in shortish:
            if r["id"] not in {p["id"] for p in picked}:
                picked.append(r)
            if len(picked) >= limit:
                break
    return picked[:limit]


def download_long_form(channel: dict[str, Any], videos: list[dict[str, Any]], fmt: str) -> list[dict[str, Any]]:
    root = project_root()
    results = []
    for v in videos:
        out_dir = root / "data" / "channels" / channel["id"] / "raw" / v["id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        existing = [p for p in out_dir.glob("*.mp4") if not p.name.endswith(".part")]
        if existing:
            log.info("Already have %s", existing[0].name)
            results.append({**v, "path": str(existing[0]), "status": "exists"})
            continue
        write_progress(
            root,
            active=True,
            stage="downloading",
            channel=channel["id"],
            video_id=v["id"],
            url=v["url"],
            title=v.get("title") or v["id"],
            goal=0,
            message=f"Downloading {channel.get('name')}: {v.get('title')}",
            error="",
        )
        log.info("DOWNLOAD %s | %s | %s views", channel["id"], v["title"], f"{v['view_count']:,}")
        try:
            info = download_video(v["url"], out_dir, fmt=fmt, download_chat=False)
            results.append({**v, "path": info["video_path"], "status": "downloaded"})
        except Exception as exc:  # noqa: BLE001
            log.error("Failed %s: %s", v["id"], exc)
            results.append({**v, "status": "error", "error": str(exc)})
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-channel", type=int, default=3, help="Long VODs to download per creator")
    ap.add_argument("--shorts", type=int, default=8, help="Top Shorts to save as context per creator")
    ap.add_argument("--download-short-refs", action="store_true", help="Also download Shorts mp4 refs")
    ap.add_argument("--fmt", default="1080")
    ap.add_argument("--channels", default="", help="Comma ids (default: all enabled)")
    ap.add_argument("--clip", action="store_true", help="After download, queue clip_one_url jobs")
    ap.add_argument("--keep-top", type=int, default=25)
    args = ap.parse_args()

    os.environ.setdefault("SPEEDCLIP_FAST_REFRAME", "1")
    os.environ.setdefault("SPEEDCLIP_FAST_LLM", "1")
    os.environ.setdefault("DRY_RUN", "true")

    cfg = load_config()
    root = project_root()
    setup_logging(root / "logs")
    channels = enabled_channels(cfg)
    if args.channels.strip():
        want = {x.strip() for x in args.channels.split(",") if x.strip()}
        channels = [c for c in channels if c.get("id") in want]
    if not channels:
        raise SystemExit("No channels enabled")

    catalog: dict[str, Any] = {"updated_at": time.time(), "creators": {}}
    downloads: list[dict[str, Any]] = []

    for ch in channels:
        log.info("=== %s ===", ch.get("name") or ch["id"])
        shorts = harvest_shorts_context(ch, args.shorts, args.download_short_refs)
        vods = pick_long_videos(ch, args.per_channel)
        got = download_long_form(ch, vods, args.fmt)
        catalog["creators"][ch["id"]] = {
            "name": ch.get("name"),
            "context_shorts": shorts,
            "downloads": got,
        }
        downloads.extend([{**g, "channel_id": ch["id"]} for g in got])

    _save_json(root / "data" / "context_shorts" / "catalog.json", catalog)
    ok = [d for d in downloads if d.get("status") in {"downloaded", "exists"}]
    write_progress(
        root,
        active=False,
        stage="downloaded",
        message=f"Auto-download done — {len(ok)} videos ready across {len(channels)} creators",
        goal=0,
        error="",
    )
    print(json.dumps({"ok": len(ok), "total": len(downloads), "channels": [c["id"] for c in channels]}, indent=2))

    if args.clip:
        py = sys.executable
        for d in ok:
            if d.get("status") == "error":
                continue
            url = d.get("url") or f"https://www.youtube.com/watch?v={d['id']}"
            cmd = [
                py,
                "-u",
                str(root / "scripts" / "clip_one_url.py"),
                url,
                "--channel",
                d["channel_id"],
                "--skip-download",
                "--vod",
                "--fmt",
                str(args.fmt),
                "--keep-top",
                str(args.keep_top),
                "--min-score",
                "15",
                "--candidates",
                "80",
            ]
            log.info("Queue clip %s", d["id"])
            flags = 0
            if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
                flags |= subprocess.CREATE_NEW_PROCESS_GROUP
            if hasattr(subprocess, "DETACHED_PROCESS"):
                flags |= subprocess.DETACHED_PROCESS
            subprocess.Popen(
                cmd,
                cwd=str(root),
                env={**os.environ, "SPEEDCLIP_FAST_REFRAME": "1", "SPEEDCLIP_FAST_LLM": "1", "DRY_RUN": "true"},
                creationflags=flags,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            # One at a time for CPU — only spawn first, user can continue overnight
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
