"""Track which source videos have already been processed."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ProcessedLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"videos": {}}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {"videos": {}}

    def save(self) -> None:
        self.path.write_text(json.dumps(self._data, indent=2), encoding="utf-8")

    def contains(self, video_id: str) -> bool:
        return video_id in self._data.get("videos", {})

    def mark(
        self,
        video_id: str,
        *,
        title: str,
        channel: str,
        url: str,
        status: str,
        clips: list[str] | None = None,
        error: str | None = None,
    ) -> None:
        self._data.setdefault("videos", {})[video_id] = {
            "title": title,
            "channel": channel,
            "url": url,
            "status": status,
            "clips": clips or [],
            "error": error,
            "processed_at": datetime.now(timezone.utc).isoformat(),
        }
        self.save()
