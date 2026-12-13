"""Delete raw / live capture files older than a retention window (default 48h)."""
from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.retention")

# Clip outputs (review / approved) are never touched here — only raw sources.
_RAW_GLOBS = (
    "data/channels/*/raw",
    "data/live",
)


def cleanup_raw(
    root: Path,
    *,
    max_age_hours: float = 48.0,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Remove raw download + live chunk trees older than max_age_hours."""
    cutoff = time.time() - max(1.0, float(max_age_hours)) * 3600.0
    removed: list[str] = []
    freed = 0
    errors: list[str] = []

    targets: list[Path] = []
    for pattern in _RAW_GLOBS:
        targets.extend(sorted(root.glob(pattern)))

    for base in targets:
        if not base.exists():
            continue
        # data/channels/<ch>/raw/<video_id> folders
        if base.name == "raw":
            for child in list(base.iterdir()):
                try:
                    if _path_mtime(child) < cutoff:
                        freed += _rm_path(child, dry_run=dry_run)
                        removed.append(str(child.relative_to(root)))
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{child}: {exc}")
            continue
        # data/live/<channel>/<session>
        if base.name == "live":
            for session in list(base.glob("*/*")):
                if not session.is_dir():
                    continue
                try:
                    if _path_mtime(session) < cutoff:
                        freed += _rm_path(session, dry_run=dry_run)
                        removed.append(str(session.relative_to(root)))
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{session}: {exc}")

    summary = {
        "max_age_hours": max_age_hours,
        "removed_count": len(removed),
        "removed": removed[:50],
        "freed_mb": round(freed / (1024 * 1024), 1),
        "dry_run": dry_run,
        "errors": errors[:10],
    }
    if removed:
        log.info(
            "Retention: removed %s raw paths (%.1f MB) older than %.0fh",
            len(removed),
            summary["freed_mb"],
            max_age_hours,
        )
    return summary


def _path_mtime(path: Path) -> float:
    if path.is_file():
        return path.stat().st_mtime
    newest = path.stat().st_mtime
    for p in path.rglob("*"):
        try:
            newest = max(newest, p.stat().st_mtime)
        except OSError:
            continue
    return newest


def _rm_path(path: Path, *, dry_run: bool) -> int:
    size = 0
    if path.is_file():
        size = path.stat().st_size
        if not dry_run:
            path.unlink(missing_ok=True)
        return size
    for p in path.rglob("*"):
        if p.is_file():
            try:
                size += p.stat().st_size
            except OSError:
                pass
    if not dry_run:
        shutil.rmtree(path, ignore_errors=True)
    return size
