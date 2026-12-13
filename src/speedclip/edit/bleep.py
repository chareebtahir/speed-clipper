"""Optional swear bleep/mute using word timestamps + lexicon hits."""
from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.edit.bleep")

_SWEAR_RE = re.compile(
    r"(fuck|shit|bitch|asshole|bc|mc|bhenchod|madarchod|chutiya|gandu|lund|lauda|randi)",
    re.IGNORECASE,
)


def find_swear_intervals(
    words: list[dict[str, Any]],
    clip_start: float,
    pad_ms: float = 80,
) -> list[tuple[float, float]]:
    pad = pad_ms / 1000.0
    intervals: list[tuple[float, float]] = []
    for w in words:
        token = (w.get("word") or "").strip()
        if not token or not _SWEAR_RE.search(token):
            continue
        s = max(0.0, float(w["start"]) - clip_start - pad)
        e = max(s + 0.05, float(w["end"]) - clip_start + pad)
        intervals.append((s, e))
    return _merge(intervals)


def apply_bleep(
    video_path: Path,
    out_path: Path,
    intervals: list[tuple[float, float]],
    freq_hz: int = 1000,
) -> Path:
    """Mute/bleep listed intervals via ffmpeg volume filters."""
    if not intervals:
        if video_path.resolve() != out_path.resolve():
            out_path.write_bytes(video_path.read_bytes())
        return out_path

    # Build volume enable expressions: mute during intervals
    parts = []
    for s, e in intervals:
        parts.append(f"volume=enable='between(t,{s:.3f},{e:.3f})':volume=0")
    af = ",".join(parts)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(video_path),
        "-af", af,
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "160k",
        str(out_path),
    ]
    try:
        subprocess.run(cmd, check=True)
        log.info("Bleeped/muted %d intervals → %s", len(intervals), out_path.name)
    except subprocess.CalledProcessError as e:
        log.warning("Bleep failed (%s); copying original", e)
        if video_path.resolve() != out_path.resolve():
            out_path.write_bytes(video_path.read_bytes())
    return out_path


def _merge(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not intervals:
        return []
    intervals = sorted(intervals)
    out = [intervals[0]]
    for s, e in intervals[1:]:
        ps, pe = out[-1]
        if s <= pe + 0.02:
            out[-1] = (ps, max(pe, e))
        else:
            out.append((s, e))
    return out
