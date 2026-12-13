"""Upload pending Shorts via YouTube Data API v3 (OAuth)."""
from __future__ import annotations

import json
import logging
import shutil
import time
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger("speed_clipper")

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
# Approximate quota cost of videos.insert
UPLOAD_QUOTA_COST = 1600


def _quota_state_path(uploaded_dir: Path) -> Path:
    return uploaded_dir.parent / "quota_state.json"


def _load_quota(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"date": str(date.today()), "uploads": 0}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        data = {}
    if data.get("date") != str(date.today()):
        return {"date": str(date.today()), "uploads": 0}
    return data


def _save_quota(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_youtube_service(client_secrets: str, token_file: str):
    """Build an authenticated YouTube API client, opening a browser on first run."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    secrets_path = Path(client_secrets)
    token_path = Path(token_file)
    if not secrets_path.exists():
        raise FileNotFoundError(
            f"Missing OAuth client secrets at {secrets_path}. "
            "Follow the Google Cloud setup steps in the project summary."
        )

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def _upload_one(
    youtube,
    video_path: Path,
    meta: dict[str, Any],
    privacy_status: str,
    max_retries: int,
    backoff: float,
) -> str:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    body = {
        "snippet": {
            "title": meta.get("title", video_path.stem)[:100],
            "description": meta.get("description", "")[:5000],
            "tags": meta.get("tags", [])[:500],
            "categoryId": "24",  # Entertainment
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True, chunksize=1024 * 1024)

    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    logger.info("Upload progress %s: %.0f%%", video_path.name, status.progress() * 100)
            video_id = response["id"]
            logger.info("Uploaded %s → https://youtube.com/shorts/%s", video_path.name, video_id)
            return video_id
        except HttpError as e:
            last_err = e
            status = getattr(e, "status_code", None) or getattr(e.resp, "status", None)
            # Retry on rate limit / transient server errors
            if status in (403, 429, 500, 503) and attempt < max_retries:
                sleep_for = backoff * attempt
                logger.warning(
                    "Upload attempt %d/%d failed (%s). Retrying in %.0fs…",
                    attempt,
                    max_retries,
                    status,
                    sleep_for,
                )
                time.sleep(sleep_for)
                continue
            raise
        except Exception as e:
            last_err = e
            if attempt < max_retries:
                sleep_for = backoff * attempt
                logger.warning(
                    "Upload attempt %d/%d error: %s. Retrying in %.0fs…",
                    attempt,
                    max_retries,
                    e,
                    sleep_for,
                )
                time.sleep(sleep_for)
                continue
            raise
    raise RuntimeError(f"Upload failed after retries: {last_err}")


def upload_pending(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    pipeline = cfg["pipeline"]
    yt_cfg = cfg.get("youtube", {})
    dry_run = bool(pipeline.get("dry_run", True))
    pending_dir = Path(pipeline["pending_dir"])
    uploaded_dir = Path(pipeline["uploaded_dir"])
    uploaded_dir.mkdir(parents=True, exist_ok=True)

    daily_limit = int(yt_cfg.get("daily_upload_limit", 5))
    max_retries = int(yt_cfg.get("max_retries", 5))
    backoff = float(yt_cfg.get("retry_backoff_sec", 30))
    privacy = str(yt_cfg.get("privacy_status", "private"))

    meta_files = sorted(pending_dir.glob("*.json"))
    results: list[dict[str, Any]] = []
    if not meta_files:
        logger.info("No pending clips to upload")
        return results

    quota_path = _quota_state_path(uploaded_dir)
    quota = _load_quota(quota_path)

    youtube = None
    if not dry_run:
        youtube = get_youtube_service(yt_cfg["client_secrets_file"], yt_cfg["token_file"])

    for meta_path in meta_files:
        if quota["uploads"] >= daily_limit:
            logger.warning(
                "Daily upload limit reached (%d). Remaining clips stay in pending.",
                daily_limit,
            )
            break

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        video_path = pending_dir / meta["clip_file"]
        if not video_path.exists():
            logger.error("Missing clip file for %s", meta_path.name)
            continue

        if dry_run:
            logger.info(
                "[DRY_RUN] Would upload %s as %r (privacy=%s)",
                video_path.name,
                meta.get("title"),
                privacy,
            )
            results.append({"file": video_path.name, "dry_run": True, "status": "skipped_dry_run"})
            continue

        try:
            yt_id = _upload_one(
                youtube,
                video_path,
                meta,
                privacy_status=privacy,
                max_retries=max_retries,
                backoff=backoff,
            )
        except Exception as e:
            logger.exception("Failed to upload %s: %s", video_path.name, e)
            results.append({"file": video_path.name, "status": "failed", "error": str(e)})
            continue

        meta["status"] = "uploaded"
        meta["youtube_video_id"] = yt_id
        meta["youtube_url"] = f"https://youtube.com/shorts/{yt_id}"

        dest_video = uploaded_dir / video_path.name
        dest_meta = uploaded_dir / meta_path.name
        shutil.move(str(video_path), str(dest_video))
        dest_meta.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        meta_path.unlink(missing_ok=True)

        quota["uploads"] = int(quota.get("uploads", 0)) + 1
        _save_quota(quota_path, quota)
        logger.info(
            "Moved to uploaded. Today's uploads: %d/%d (~%d quota units)",
            quota["uploads"],
            daily_limit,
            quota["uploads"] * UPLOAD_QUOTA_COST,
        )
        results.append({"file": video_path.name, "youtube_video_id": yt_id, "status": "uploaded"})

    return results
