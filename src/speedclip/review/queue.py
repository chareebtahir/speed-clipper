"""Review queue — approve or reject candidates before upload."""
from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.review")


def review_dir(cfg: dict[str, Any], root: Path) -> Path:
    p = root / (cfg.get("paths") or {}).get("output_dir", "output") / "review"
    p.mkdir(parents=True, exist_ok=True)
    return p


def enqueue_for_review(clip_meta: dict[str, Any], review_root: Path, channel_id: str) -> Path:
    """Copy clip into review queue with metadata JSON."""
    dest = review_root / channel_id
    dest.mkdir(parents=True, exist_ok=True)
    clip_id = clip_meta.get("clip_id") or Path(clip_meta["clip_path"]).stem
    item_dir = dest / clip_id
    item_dir.mkdir(parents=True, exist_ok=True)

    src_clip = Path(clip_meta["clip_path"])
    dst_clip = item_dir / src_clip.name
    if src_clip.resolve() != dst_clip.resolve():
        shutil.copy2(src_clip, dst_clip)

    if clip_meta.get("thumb_path") and Path(clip_meta["thumb_path"]).exists():
        shutil.copy2(clip_meta["thumb_path"], item_dir / Path(clip_meta["thumb_path"]).name)

    record = {
        **clip_meta,
        "clip_path": str(dst_clip),
        "status": "pending_review",
        "channel_id": channel_id,
        "queued_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path = item_dir / "meta.json"
    meta_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    log.info("Queued for review: %s", item_dir)
    return meta_path


def list_pending(review_root: Path) -> list[dict[str, Any]]:
    items = []
    for meta in review_root.glob("*/*/meta.json"):
        data = json.loads(meta.read_text(encoding="utf-8"))
        if data.get("status") == "pending_review":
            data["_meta_path"] = str(meta)
            items.append(data)
    items.sort(key=lambda x: x.get("viral_score", 0), reverse=True)
    return items


def decide(
    meta_path: Path,
    decision: str,
    title_index: int | None = None,
    approved_dir: Path | None = None,
    rejected_dir: Path | None = None,
) -> dict[str, Any]:
    data = json.loads(meta_path.read_text(encoding="utf-8"))
    decision = decision.lower().strip()
    if decision not in {"approve", "reject"}:
        raise ValueError("decision must be approve or reject")

    if title_index is not None and data.get("packaging"):
        data["packaging"]["selected_title_index"] = int(title_index)

    data["status"] = "approved" if decision == "approve" else "rejected"
    data["reviewed_at"] = datetime.now(timezone.utc).isoformat()
    meta_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    item_dir = meta_path.parent
    target_root = approved_dir if decision == "approve" else rejected_dir
    if target_root:
        channel_id = data.get("channel_id") or "unknown"
        dest = target_root / channel_id / item_dir.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(item_dir), str(dest))
        data["_moved_to"] = str(dest)
        # Fix media paths to the new location (phone / hub gallery use these)
        mp4s = sorted(dest.glob("*.mp4"))
        if mp4s:
            data["clip_path"] = str(mp4s[0])
        thumbs = list(dest.glob("*thumb*.jpg")) + list(dest.glob("*.jpg"))
        if thumbs:
            data["thumb_path"] = str(thumbs[0])
        (dest / "meta.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        log.info("%s → %s", decision, dest)
    return data


def list_approved(approved_root: Path, limit: int = 200) -> list[dict[str, Any]]:
    """Newest approved clips first (for hub / phone gallery)."""
    items: list[dict[str, Any]] = []
    if not approved_root.exists():
        return items
    for meta in approved_root.glob("*/*/meta.json"):
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except Exception:
            continue
        data["_meta_path"] = str(meta)
        data["_folder"] = str(meta.parent)
        items.append(data)

    def sort_key(x: dict[str, Any]) -> str:
        return str(x.get("reviewed_at") or x.get("queued_at") or "")

    items.sort(key=sort_key, reverse=True)
    return items[: max(1, int(limit))]
