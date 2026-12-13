"""Build SRT captions for a clip window and burn them into the video with FFmpeg."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any


def _fmt_ts(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def segments_for_window(
    transcript: dict[str, Any],
    start: float,
    end: float,
) -> list[dict[str, Any]]:
    segs = []
    for seg in transcript.get("segments", []):
        s = float(seg["start"])
        e = float(seg["end"])
        if e <= start or s >= end:
            continue
        segs.append(
            {
                "start": max(0.0, s - start),
                "end": max(0.0, min(end, e) - start),
                "text": str(seg.get("text", "")).strip(),
            }
        )
    return [s for s in segs if s["end"] > s["start"] and s["text"]]


def write_srt(segments: list[dict[str, Any]], path: Path) -> Path:
    lines: list[str] = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{_fmt_ts(seg['start'])} --> {_fmt_ts(seg['end'])}")
        lines.append(seg["text"].replace("\n", " "))
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def burn_captions(video_path: Path, srt_path: Path, out_path: Path) -> Path:
    """Burn SRT into the video. Uses force_style for Shorts-friendly captions."""
    # Escape path for ffmpeg subtitles filter on Windows
    srt_escaped = srt_path.resolve().as_posix().replace(":", "\\:")
    style = (
        "FontName=Arial,FontSize=16,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
        "BorderStyle=3,Outline=2,Shadow=0,Alignment=2,MarginV=60"
    )
    vf = f"subtitles='{srt_escaped}':force_style='{style}'"
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-c:a",
        "copy",
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        # Fallback: try with escaped backslashes style path
        alt = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:")
        vf = f"subtitles={alt}:force_style='{style}'"
        cmd[cmd.index("-vf") + 1] = vf
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(f"Caption burn-in failed: {proc.stderr.strip()}")
    return out_path


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = re.sub(r"[^\w\s\-]+", "", name, flags=re.UNICODE)
    cleaned = re.sub(r"\s+", "_", cleaned).strip("_")
    return (cleaned or "clip")[:max_len]
