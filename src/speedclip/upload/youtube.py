"""YouTube Shorts upload via Data API v3 (OAuth) with quota-aware retries."""
from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.upload.youtube")

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def get_youtube_service(credentials_dir: Path):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds_file = credentials_dir / "client_secret.json"
    token_file = credentials_dir / "youtube_token.json"
    if not creds_file.exists():
        raise FileNotFoundError(
            f"Missing {creds_file}. Create a Google Cloud OAuth client and save it there."
        )

    creds = None
    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(creds_file), SCOPES)
            creds = flow.run_local_server(port=0)
        token_file.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def upload_approved_clips(
    approved_root: Path,
    uploaded_root: Path,
    cfg: dict[str, Any],
    credentials_dir: Path,
) -> list[dict[str, Any]]:
    dry = bool(cfg.get("dry_run", True))
    upload_cfg = cfg.get("upload") or {}
    max_retries = int(upload_cfg.get("max_retries", 5))
    daily_quota = int(upload_cfg.get("daily_quota_units", 10000))
    cost = int(upload_cfg.get("upload_cost_units", 1600))

    quota_path = credentials_dir / "youtube_quota.json"
    used = _load_quota(quota_path)

    results = []
    metas = list(approved_root.glob("*/*/meta.json"))
    if not metas:
        log.info("No approved clips to upload")
        return results

    youtube = None
    if not dry:
        youtube = get_youtube_service(credentials_dir)

    for meta_path in metas:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        if data.get("status") != "approved":
            continue
        if used + cost > daily_quota:
            log.warning("YouTube daily quota nearly exhausted (%s/%s). Stopping uploads.", used, daily_quota)
            break

        packaging = data.get("packaging") or {}
        titles = packaging.get("title_options") or ["Untitled Short"]
        idx = int(packaging.get("selected_title_index", 0))
        title = titles[min(idx, len(titles) - 1)]
        yt = (packaging.get("platforms") or {}).get("youtube_shorts") or {}
        description = yt.get("description") or packaging.get("description") or ""
        tags = yt.get("tags") or packaging.get("tags") or []
        clip_path = Path(data["clip_path"])
        # Prefer clip inside approved folder
        local_clip = meta_path.parent / Path(data["clip_path"]).name
        if local_clip.exists():
            clip_path = local_clip

        if dry:
            log.info("DRY_RUN upload skip: %s — %s", title, clip_path)
            results.append({"dry_run": True, "title": title, "clip_path": str(clip_path)})
            continue

        ok = False
        last_err = None
        for attempt in range(1, max_retries + 1):
            try:
                video_id = _do_upload(youtube, clip_path, title, description, tags, data.get("thumb_path"))
                used += cost
                _save_quota(quota_path, used)
                data["status"] = "uploaded"
                data["youtube_video_id"] = video_id
                data["youtube_url"] = f"https://youtube.com/shorts/{video_id}"
                meta_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
                dest = uploaded_root / data.get("channel_id", "unknown") / meta_path.parent.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.move(str(meta_path.parent), str(dest))
                results.append({"video_id": video_id, "title": title, "path": str(dest)})
                log.info("Uploaded %s → %s", title, video_id)
                ok = True
                break
            except Exception as e:
                last_err = e
                wait = min(60, 2 ** attempt)
                log.warning("Upload attempt %s failed: %s (retry in %ss)", attempt, e, wait)
                time.sleep(wait)
        if not ok:
            log.error("Giving up on %s: %s", clip_path, last_err)
            results.append({"error": str(last_err), "clip_path": str(clip_path)})
    return results


def _do_upload(youtube, clip_path: Path, title: str, description: str, tags: list, thumb_path: str | None) -> str:
    from googleapiclient.http import MediaFileUpload

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:15],
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(clip_path), mimetype="video/mp4", resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log.info("Upload progress %.0f%%", status.progress() * 100)
    video_id = resp["id"]
    if thumb_path and Path(thumb_path).exists():
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(str(thumb_path)),
            ).execute()
        except Exception as e:
            log.warning("Thumbnail set failed: %s", e)
    return video_id


def _load_quota(path: Path) -> int:
    from datetime import date

    if not path.exists():
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("day") != str(date.today()):
        return 0
    return int(data.get("used", 0))


def _save_quota(path: Path, used: int) -> None:
    from datetime import date

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"day": str(date.today()), "used": used}, indent=2), encoding="utf-8")
