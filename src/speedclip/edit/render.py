"""Cut, reframe, caption, loudnorm — produce final 9:16 short."""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path
from typing import Any

from ..signals.transcript import words_in_range
from .bleep import apply_bleep, find_swear_intervals
from .captions import write_ass
from .reframe import reframe_clip

log = logging.getLogger("speedclip.edit.render")


def render_clip(
    source_path: Path,
    candidate: dict[str, Any],
    transcript: dict[str, Any],
    out_dir: Path,
    cfg: dict[str, Any],
    clip_index: int,
) -> dict[str, Any]:
    edit = cfg.get("edit") or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"clip_{clip_index:02d}"
    cut_path = out_dir / f"{stem}.cut.mp4"
    framed_path = out_dir / f"{stem}.framed.mp4"
    final_path = out_dir / f"{stem}.mp4"
    ass_path = out_dir / f"{stem}.ass"
    thumb_path = out_dir / f"{stem}_thumb.jpg"

    start = float(candidate["start_time"])
    end = float(candidate["end_time"])
    # Trim a bit of dead air if filler trimming enabled
    if edit.get("trim_filler", True):
        start, end = _trim_to_speech(transcript, start, end)

    log.info("Rendering %s %.1f→%.1f", stem, start, end)

    words = words_in_range(transcript, start, end)
    hook = candidate.get("hook_on_screen") or "WAIT FOR IT"
    write_ass(
        words,
        ass_path,
        hook=hook,
        hook_seconds=float(edit.get("hook_display_seconds", 2.0)),
        clip_start=start,
        clip_end=end,
    )

    # Overnight / mass mode: one ffmpeg pass (cut + blur 9:16 + captions)
    if os.environ.get("SPEEDCLIP_FAST_REFRAME", "").strip() in {"1", "true", "yes"}:
        return _render_fast_one_pass(
            source_path,
            final_path,
            thumb_path,
            ass_path,
            start,
            end,
            candidate,
            words,
            edit,
        )

    _ffmpeg_cut(source_path, cut_path, start, end)

    layout = edit.get("gameplay_layout", "blur_bg")
    reframe_clip(cut_path, framed_path, layout=layout)

    # Burn captions + loudnorm
    ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")
    vf = f"ass='{ass_escaped}'"
    af = "anull"
    if edit.get("loudnorm", True):
        i = edit.get("loudnorm_i", -14)
        tp = edit.get("loudnorm_tp", -1.5)
        lra = edit.get("loudnorm_lra", 11)
        af = f"loudnorm=I={i}:TP={tp}:LRA={lra}"

    # Shorts-standard export: 1080x1920 @ 30fps, AAC 48kHz
    common_out = [
        "-r", "30",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
    ]
    # Copy ASS next to output with a simple name — Windows drive-colon escaping is fragile
    ass_local = out_dir / f"{stem}_burn.ass"
    try:
        ass_local.write_text(ass_path.read_text(encoding="utf-8"), encoding="utf-8")
    except Exception:
        ass_local = ass_path
    ass_filter = str(ass_local).replace("\\", "/").replace(":", "\\:")
    vf = f"scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,ass='{ass_filter}'"
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(framed_path),
        "-vf", vf,
        "-af", af,
        *common_out,
        str(final_path),
    ]
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError:
        log.warning("Caption burn-in failed; writing without ASS")
        cmd2 = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(framed_path),
            "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2",
            "-af", af,
            *common_out,
            str(final_path),
        ]
        subprocess.run(cmd2, check=True)
    if ass_local != ass_path:
        ass_local.unlink(missing_ok=True)

    _pick_thumbnail(framed_path, thumb_path, words, start)

    bleeped = False
    if edit.get("bleep_swearing", False) or candidate.get("bleep_swearing"):
        intervals = find_swear_intervals(
            words,
            clip_start=start,
            pad_ms=float(edit.get("bleep_pad_ms", 80)),
        )
        if intervals:
            bleep_path = out_dir / f"{stem}.bleep.mp4"
            apply_bleep(final_path, bleep_path, intervals, freq_hz=int(edit.get("bleep_freq_hz", 1000)))
            if bleep_path.exists():
                final_path.unlink(missing_ok=True)
                bleep_path.rename(final_path)
                bleeped = True

    # Cleanup intermediates
    cut_path.unlink(missing_ok=True)
    framed_path.unlink(missing_ok=True)

    return {
        **candidate,
        "clip_path": str(final_path),
        "thumb_path": str(thumb_path),
        "ass_path": str(ass_path),
        "start_time": start,
        "end_time": end,
        "duration": end - start,
        "bleeped": bleeped,
        "risk_flags": candidate.get("risk_flags") or {},
        "moment_type": candidate.get("moment_type"),
    }


def _render_fast_one_pass(
    source_path: Path,
    final_path: Path,
    thumb_path: Path,
    ass_path: Path,
    start: float,
    end: float,
    candidate: dict[str, Any],
    words: list[dict[str, Any]],
    edit: dict[str, Any],
) -> dict[str, Any]:
    """Single-encode HD Short: seek → blur fill → burn ASS → loudnorm."""
    ass_local = final_path.parent / (final_path.stem + "_burn.ass")
    ass_local.write_text(ass_path.read_text(encoding="utf-8"), encoding="utf-8")
    ass_filter = str(ass_local).replace("\\", "/").replace(":", "\\:")
    fc = (
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
        f"crop=1080:1920,gblur=sigma=16[back];"
        f"[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fore];"
        f"[back][fore]overlay=(W-w)/2:(H-h)/2,ass='{ass_filter}',format=yuv420p[vout]"
    )
    af = "anull"
    if edit.get("loudnorm", True):
        af = (
            f"loudnorm=I={edit.get('loudnorm_i', -14)}:"
            f"TP={edit.get('loudnorm_tp', -1.5)}:"
            f"LRA={edit.get('loudnorm_lra', 11)}"
        )
    dur = max(0.5, end - start)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", f"{start:.3f}",
        "-t", f"{dur:.3f}",
        "-i", str(source_path),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "0:a?",
        "-af", af,
        "-r", "30",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(final_path),
    ]
    log.info("FAST one-pass render %.1fs", dur)
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError:
        # Fallback without ASS
        fc2 = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,gblur=sigma=16[back];"
            f"[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fore];"
            f"[back][fore]overlay=(W-w)/2:(H-h)/2,format=yuv420p[vout]"
        )
        cmd[cmd.index("-filter_complex") + 1] = fc2
        subprocess.run(cmd, check=True)
    ass_local.unlink(missing_ok=True)

    # Cheap thumb from final
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-ss", "1", "-i", str(final_path), "-frames:v", "1", str(thumb_path),
        ],
        check=False,
    )
    return {
        **candidate,
        "clip_path": str(final_path),
        "thumb_path": str(thumb_path),
        "ass_path": str(ass_path),
        "start_time": start,
        "end_time": end,
        "duration": end - start,
        "bleeped": False,
        "risk_flags": candidate.get("risk_flags") or {},
        "moment_type": candidate.get("moment_type"),
    }


def _ffmpeg_cut(source: Path, dest: Path, start: float, end: float) -> None:
    # -ss after -i for frame-accurate cuts; normalize audio rate early
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(source),
        "-ss", f"{start:.3f}",
        "-to", f"{end:.3f}",
        "-r", "30",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        str(dest),
    ]
    subprocess.run(cmd, check=True)


_FILLER = {
    "um", "uh", "uhh", "umm", "like", "you know", "i mean", "basically",
    "literally", "so", "and", "yeah", "okay", "ok", "right", "well",
}


def _trim_to_speech(transcript: dict[str, Any], start: float, end: float) -> tuple[float, float]:
    """Snap to speech and skip leading/trailing filler words when possible."""
    segs = [
        s
        for s in transcript.get("segments", [])
        if not (s["end"] < start or s["start"] > end)
    ]
    if not segs:
        return start, end

    words: list[dict[str, Any]] = []
    for s in segs:
        for w in s.get("words") or []:
            words.append(w)
        if not s.get("words"):
            words.append({"word": s.get("text", ""), "start": s["start"], "end": s["end"]})

    def is_filler(token: str) -> bool:
        t = token.strip().lower().strip(".,!?\"'")
        return (not t) or t in _FILLER

    # Advance start past leading filler
    new_start = max(start, float(segs[0]["start"]) - 0.1)
    for w in words:
        if float(w["start"]) < start - 0.05:
            continue
        if is_filler(str(w.get("word", ""))):
            new_start = max(new_start, float(w["end"]))
            continue
        new_start = max(start, float(w["start"]) - 0.12)
        break

    # Trim trailing filler
    new_end = min(end, float(segs[-1]["end"]) + 0.2)
    for w in reversed(words):
        if float(w["end"]) > end + 0.05:
            continue
        if is_filler(str(w.get("word", ""))):
            new_end = min(new_end, float(w["start"]))
            continue
        new_end = min(end, float(w["end"]) + 0.2)
        break

    if new_end - new_start < 15:
        return start, end
    return new_start, new_end


def _pick_thumbnail(
    video_path: Path,
    thumb_path: Path,
    words: list[dict[str, Any]],
    clip_start: float,
) -> None:
    """Pick the most expressive frame via Laplacian variance + face presence."""
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    nframes = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if nframes <= 0:
        cap.release()
        return

    # Sample ~12 candidate frames, biased to first half (hook face)
    sample_idxs = sorted(
        set(
            int(i)
            for i in np.linspace(max(1, int(nframes * 0.05)), max(2, int(nframes * 0.55)), 12)
        )
    )
    if words:
        densest = words[min(len(words) // 3, len(words) - 1)]
        local_t = max(0.0, float(densest["start"]) - clip_start)
        sample_idxs.append(int(min(nframes - 1, local_t * fps)))

    cascade_path = ""
    try:
        cascade_path = str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
    except Exception:
        cascade_path = ""
    face = cv2.CascadeClassifier(cascade_path) if cascade_path and Path(cascade_path).exists() else None

    best_score = -1.0
    best_frame = None
    for idx in sample_idxs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ret, frame = cap.read()
        if not ret:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        face_bonus = 0.0
        if face is not None and not face.empty():
            faces = face.detectMultiScale(gray, 1.1, 4, minSize=(40, 40))
            if len(faces):
                face_bonus = 2500.0 + float(max(f[2] * f[3] for f in faces)) * 0.05
        score = sharp + face_bonus
        if score > best_score:
            best_score = score
            best_frame = frame
    cap.release()
    if best_frame is not None:
        cv2.imwrite(str(thumb_path), best_frame)
