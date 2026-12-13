"""Never clip the same source video twice; never upload the same Short twice.

Ledgers (all under data/):
  clipped_videos.json    video_id -> {channel_id, at, clips}
  uploaded_moments.json  platform -> [{clip_id, video_id, start, end, at}]
  upload_inflight.json   "platform:clip_id" -> unix time (upload started, not confirmed)
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.dedupe")

OVERLAP_RATIO = 0.5
_BUCKETS = ("review", "approved", "rejected", "pending", "uploaded")


def _read(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    raw = path.read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        obj, _ = json.JSONDecoder().raw_decode(raw)
        return obj


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _iter_metas(root: Path):
    out = root / "output"
    for bucket in _BUCKETS:
        base = out / bucket
        if not base.exists():
            continue
        for meta_path in base.glob("*/*/meta.json"):
            try:
                yield meta_path, json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue


# ---------------------------------------------------------------- clipping


def _clipped_path(root: Path) -> Path:
    return root / "data" / "clipped_videos.json"


def _seed_clipped(root: Path) -> dict[str, Any]:
    ledger: dict[str, Any] = {}
    processed = _read(root / "data" / "processed.json", {})
    if isinstance(processed, dict):
        for vid, info in processed.items():
            status = info.get("status") if isinstance(info, dict) else info
            if status in {"clipped", "done"}:
                ledger[str(vid)] = {"channel_id": "", "at": 0, "clips": 0, "source": "processed"}
    for _p, meta in _iter_metas(root):
        vid = str(meta.get("video_id") or "")
        if not vid:
            continue
        row = ledger.setdefault(vid, {"channel_id": "", "at": 0, "clips": 0, "source": "output"})
        row["channel_id"] = row.get("channel_id") or str(meta.get("channel_id") or "")
        row["clips"] = int(row.get("clips") or 0) + 1
    pending = root / "output" / "pending"
    if pending.exists():
        for ch in pending.iterdir():
            if ch.is_dir():
                for vid_dir in ch.iterdir():
                    if vid_dir.is_dir():
                        ledger.setdefault(vid_dir.name, {"channel_id": ch.name, "at": 0, "clips": 0, "source": "pending"})
    _write(_clipped_path(root), ledger)
    log.info("Seeded clipped-video ledger with %d videos", len(ledger))
    return ledger


def clipped_videos(root: Path) -> dict[str, Any]:
    path = _clipped_path(root)
    if not path.exists():
        return _seed_clipped(root)
    data = _read(path, {})
    return data if isinstance(data, dict) else {}


def is_video_clipped(root: Path, video_id: str) -> bool:
    return str(video_id) in clipped_videos(root)


def mark_video_clipped(root: Path, video_id: str, channel_id: str, clips: int, status: str = "done") -> None:
    ledger = clipped_videos(root)
    ledger[str(video_id)] = {
        "channel_id": channel_id,
        "at": int(time.time()),
        "clips": int(clips),
        "status": status,
    }
    _write(_clipped_path(root), ledger)


def force_reclip() -> bool:
    return os.environ.get("SPEEDCLIP_FORCE_RECLIP", "").strip().lower() in {"1", "true", "yes"}


# ---------------------------------------------------------------- uploading


def _moments_path(root: Path) -> Path:
    return root / "data" / "uploaded_moments.json"


def _inflight_path(root: Path) -> Path:
    return root / "data" / "upload_inflight.json"


def _moment(meta: dict, clip_id: str) -> dict[str, Any] | None:
    vid = str(meta.get("video_id") or "")
    if meta.get("live"):
        # live clip times are relative to their chunk: key on "<stream>_<chunk>"
        vid = clip_id.rsplit("_", 2)[0]
    try:
        start = float(meta.get("start_time", meta.get("start")))
        end = float(meta.get("end_time", meta.get("end")))
    except (TypeError, ValueError):
        return None
    if not vid or end <= start:
        return None
    return {"clip_id": clip_id, "video_id": vid, "start": round(start, 2), "end": round(end, 2)}


def _load_meta(clip: dict) -> dict:
    try:
        return json.loads(Path(clip.get("meta") or "").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _seed_moments(root: Path) -> dict[str, list]:
    yt = set((_read(root / "output" / "schedule_state.json", {}) or {}).get("scheduled") or [])
    tt = set((_read(root / "output" / "tiktok_state.json", {}) or {}).get("uploaded") or [])
    moments: dict[str, list] = {"youtube": [], "tiktok": []}
    for meta_path, meta in _iter_metas(root):
        cid = str(meta.get("clip_id") or meta_path.parent.name)
        m = _moment(meta, cid)
        if not m:
            continue
        if cid in yt:
            moments["youtube"].append({**m, "at": 0})
        if cid in tt:
            moments["tiktok"].append({**m, "at": 0})
    _write(_moments_path(root), moments)
    log.info("Seeded upload ledger: youtube=%d tiktok=%d", len(moments["youtube"]), len(moments["tiktok"]))
    return moments


def sync_moments(root: Path) -> int:
    """Add clips the state files say are posted but the moment ledger doesn't know yet."""
    moments = uploaded_moments(root)
    want = {
        "youtube": set((_read(root / "output" / "schedule_state.json", {}) or {}).get("scheduled") or []),
        "tiktok": set((_read(root / "output" / "tiktok_state.json", {}) or {}).get("uploaded") or []),
    }
    missing = {p: ids - {r.get("clip_id") for r in moments.get(p) or []} for p, ids in want.items()}
    if not any(missing.values()):
        return 0
    added = 0
    for meta_path, meta in _iter_metas(root):
        cid = str(meta.get("clip_id") or meta_path.parent.name)
        for platform, ids in missing.items():
            if cid in ids:
                m = _moment(meta, cid)
                if m:
                    moments.setdefault(platform, []).append({**m, "at": 0})
                    added += 1
    if added:
        moments.pop("_index", None)
        _write(_moments_path(root), moments)
    return added


def uploaded_moments(root: Path) -> dict[str, list]:
    path = _moments_path(root)
    if not path.exists():
        return _seed_moments(root)
    data = _read(path, {})
    return data if isinstance(data, dict) else {}


def _overlaps(a: dict, b: dict) -> bool:
    if a["video_id"] != b["video_id"]:
        return False
    inter = min(a["end"], b["end"]) - max(a["start"], b["start"])
    shorter = min(a["end"] - a["start"], b["end"] - b["start"])
    return shorter > 0 and inter / shorter >= OVERLAP_RATIO


def duplicate_of(root: Path, platform: str, clip: dict, moments: dict | None = None) -> str | None:
    """clip_id of an already-uploaded Short covering the same moment, else None."""
    m = _moment(_load_meta(clip), clip["clip_id"])
    if not m:
        return None
    moments = moments if moments is not None else uploaded_moments(root)
    index = moments.setdefault("_index", {})
    if platform not in index:
        by_vid: dict[str, list] = {}
        for row in moments.get(platform) or []:
            by_vid.setdefault(row.get("video_id"), []).append(row)
        index[platform] = by_vid
    for prev in index[platform].get(m["video_id"], []):
        if prev.get("clip_id") != clip["clip_id"] and _overlaps(m, prev):
            return str(prev.get("clip_id"))
    return None


def record_upload(root: Path, platform: str, clip: dict) -> None:
    moments = uploaded_moments(root)
    moments.pop("_index", None)
    rows = moments.setdefault(platform, [])
    if any(r.get("clip_id") == clip["clip_id"] for r in rows):
        return
    m = _moment(_load_meta(clip), clip["clip_id"])
    if m:
        rows.append({**m, "at": int(time.time())})
        _write(_moments_path(root), moments)


def inflight(root: Path) -> dict[str, float]:
    data = _read(_inflight_path(root), {})
    return data if isinstance(data, dict) else {}


def is_inflight(root: Path, platform: str, clip_id: str) -> bool:
    return f"{platform}:{clip_id}" in inflight(root)


def begin_upload(root: Path, platform: str, clip_id: str) -> None:
    data = inflight(root)
    data[f"{platform}:{clip_id}"] = time.time()
    _write(_inflight_path(root), data)


def end_upload(root: Path, platform: str, clip_id: str) -> None:
    data = inflight(root)
    if data.pop(f"{platform}:{clip_id}", None) is not None:
        _write(_inflight_path(root), data)


def resolve_inflight(root: Path, platform: str, clip_id: str, uploaded: bool) -> None:
    """Settle an interrupted upload: uploaded=True marks it posted, False lets it retry."""
    if uploaded:
        state_path = root / "output" / ("schedule_state.json" if platform == "youtube" else "tiktok_state.json")
        key = "scheduled" if platform == "youtube" else "uploaded"
        state = _read(state_path, {})
        done = set(state.get(key) or [])
        done.add(clip_id)
        state[key] = sorted(done)
        (state.get("failures") or {}).pop(clip_id, None)
        _write(state_path, state)
        metas = list((root / "output").glob(f"*/*/{clip_id}/meta.json"))
        if metas:
            record_upload(root, platform, {"clip_id": clip_id, "meta": str(metas[0])})
    end_upload(root, platform, clip_id)


_LIMIT_PHRASES = (
    "daily upload limit",
    "upload limit reached",
    "reached your daily",
    "exceeded the number of videos",
    "too many videos",
    "try again tomorrow",
    "limit exceeded",
)


def youtube_limit_hit(text: str) -> bool:
    low = (text or "").lower()
    return any(p in low for p in _LIMIT_PHRASES)


def mark_youtube_paused(root: Path, reason: str, hours: float = 20.0) -> None:
    _write(root / "data" / "youtube_quota.json", {
        "until": time.time() + hours * 3600,
        "reason": (reason or "")[:300],
        "at": int(time.time()),
    })


def youtube_paused(root: Path) -> str | None:
    data = _read(root / "data" / "youtube_quota.json", {})
    if isinstance(data, dict) and float(data.get("until") or 0) > time.time():
        return str(data.get("reason") or "YouTube daily limit")
    return None


# ---------------------------------------------------------------- uploader lock

_lock_handle = None


def acquire_uploader_lock(root: Path) -> bool:
    """One uploader process at a time (dual or YouTube-only), across the whole machine."""
    global _lock_handle
    import msvcrt

    path = root / "logs" / "uploader.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "a+")
    try:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        fh.close()
        return False
    fh.seek(0)
    fh.truncate()
    fh.write(str(os.getpid()))
    fh.flush()
    _lock_handle = fh
    return True
