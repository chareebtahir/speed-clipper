"""Simple progress file so the hub can show made / left / stage."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def progress_path(root: Path) -> Path:
    p = root / "output" / "hub_progress.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def read_progress(root: Path) -> dict[str, Any]:
    path = progress_path(root)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_progress(root: Path, **fields: Any) -> dict[str, Any]:
    path = progress_path(root)
    data = read_progress(root)
    data.update(fields)
    data["updated_at"] = time.time()
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def count_clips_for_video(root: Path, video_id: str) -> dict[str, int]:
    """Count metas whose folder name starts with video_id_ across review/approved."""
    if not video_id:
        return {"review": 0, "approved": 0, "made": 0}
    review = approved = 0
    for folder, key in (
        (root / "output" / "review", "review"),
        (root / "output" / "approved", "approved"),
    ):
        if not folder.exists():
            continue
        n = 0
        for meta in folder.glob("*/*/meta.json"):
            if meta.parent.name.startswith(f"{video_id}_") or meta.parent.name == video_id:
                n += 1
        if key == "review":
            review = n
        else:
            approved = n
    return {"review": review, "approved": approved, "made": review + approved}


def summarize_progress(root: Path) -> dict[str, Any]:
    data = read_progress(root)
    video_id = str(data.get("video_id") or "")
    goal = int(data.get("goal") or 0)
    counts = count_clips_for_video(root, video_id) if video_id else {"review": 0, "approved": 0, "made": 0}
    made = int(counts["made"])
    left = max(0, goal - made) if goal else 0
    pct = int(round(100 * made / goal)) if goal else 0
    stage = str(data.get("stage") or "idle")
    label = {
        "idle": "Idle — nothing running",
        "queued": "Queued — starting soon",
        "downloading": "Recording livestream in chunks…",
        "downloaded": "Download done — preparing to clip",
        "transcribing": "Listening / transcribing audio…",
        "scoring": "Finding the best moments…",
        "rendering": "Clipping from live chunks…",
        "done": "Finished this video",
        "error": "Stopped with an error",
    }.get(stage, stage)

    return {
        "active": bool(data.get("active")),
        "stage": stage,
        "stage_label": label,
        "title": data.get("title") or data.get("url") or "",
        "url": data.get("url") or "",
        "channel": data.get("channel") or "",
        "video_id": video_id,
        "goal": goal,
        "made": made,
        "left": left,
        "percent": min(100, pct),
        "in_review": counts["review"],
        "approved_from_job": counts["approved"],
        "message": data.get("message") or "",
        "error": data.get("error") or "",
        "updated_at": data.get("updated_at"),
    }
