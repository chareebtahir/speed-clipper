"""Record a live stream into rolling local chunks via streamlink or yt-dlp."""
from __future__ import annotations

import logging
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from ..util import yt_dlp_cmd

log = logging.getLogger("speedclip.live.recorder")


def resolve_recorder(preferred: str = "auto") -> str:
    if preferred == "streamlink" and shutil.which("streamlink"):
        return "streamlink"
    if preferred == "yt-dlp":
        return "yt-dlp"
    if preferred == "auto":
        if shutil.which("streamlink"):
            return "streamlink"
        return "yt-dlp"
    return preferred


def record_rolling_chunks(
    live_url: str,
    out_dir: Path,
    chunk_seconds: int = 120,
    recorder: str = "auto",
    on_chunk: Callable[[Path], None] | None = None,
    stop_event: threading.Event | None = None,
    max_height: int = 1080,
) -> None:
    """
    Continuously record into chunk_0001.mp4, chunk_0002.mp4, ...
    Calls on_chunk(path) when each chunk file is finalized.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    stop_event = stop_event or threading.Event()
    backend = resolve_recorder(recorder)
    log.info(
        "LIVE recorder=%s url=%s chunk=%ss maxh=%s → %s",
        backend,
        live_url,
        chunk_seconds,
        max_height,
        out_dir,
    )

    if backend == "streamlink":
        _record_streamlink_pipe(live_url, out_dir, chunk_seconds, on_chunk, stop_event, max_height)
    else:
        _record_ytdlp_slice(live_url, out_dir, chunk_seconds, on_chunk, stop_event, max_height)


def _terminate(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _ffprobe_duration(path: Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            text=True,
            timeout=20,
            stderr=subprocess.DEVNULL,
        )
        return float((out or "0").strip() or 0)
    except Exception:
        return 0.0


def _record_streamlink_pipe(
    live_url: str,
    out_dir: Path,
    chunk_seconds: int,
    on_chunk: Callable[[Path], None] | None,
    stop_event: threading.Event,
    max_height: int,
) -> None:
    pattern = str(out_dir / "chunk_%04d.mp4")
    quality = f"best[height<={max_height}]/best"
    err_log = out_dir / "streamlink.err.log"
    with err_log.open("w", encoding="utf-8", errors="replace") as errf:
        sl = subprocess.Popen(
            ["streamlink", "--stdout", live_url, quality],
            stdout=subprocess.PIPE,
            stderr=errf,
        )
        ff = subprocess.Popen(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-c",
                "copy",
                "-f",
                "segment",
                "-segment_time",
                str(chunk_seconds),
                "-reset_timestamps",
                "1",
                pattern,
            ],
            stdin=sl.stdout,
            stdout=subprocess.DEVNULL,
            stderr=errf,
        )
    if sl.stdout:
        sl.stdout.close()
    _watch_segment_files(out_dir, on_chunk, stop_event, procs=(sl, ff))


def _record_ytdlp_slice(
    live_url: str,
    out_dir: Path,
    chunk_seconds: int,
    on_chunk: Callable[[Path], None] | None,
    stop_event: threading.Event,
    max_height: int,
) -> None:
    """
    yt-dlp grows live_raw.mp4; every chunk_seconds of *new* duration we cut a closed
    chunk with ffmpeg (copy). This works on YouTube live where ffmpeg -f segment on a
    growing MP4 usually fails.
    """
    for old in out_dir.glob("live_raw*"):
        if old.suffix == ".log":
            continue
        try:
            old.unlink()
        except OSError:
            pass

    out_tmpl = str(out_dir / "live_raw.%(ext)s")
    fmt = (
        f"bestvideo[height<={max_height}]+bestaudio/"
        f"bv*[height<={max_height}]+ba/best[height<={max_height}]/b"
    )
    err_log = out_dir / "ytdlp.err.log"
    cmd = [
        *yt_dlp_cmd(),
        "-f",
        fmt,
        "--no-part",
        "--no-playlist",
        "--merge-output-format",
        "mp4",
        "-o",
        out_tmpl,
        live_url,
    ]
    with err_log.open("w", encoding="utf-8", errors="replace") as errf:
        ytdlp = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=errf)

    raw: Path | None = None
    for _ in range(180):
        cands = [p for p in out_dir.glob("live_raw*") if p.is_file() and not p.name.endswith(".log")]
        cands = sorted(cands, key=lambda p: p.stat().st_mtime, reverse=True)
        if cands and cands[0].stat().st_size > 300_000:
            raw = cands[0]
            break
        if stop_event.is_set():
            _terminate(ytdlp)
            return
        if ytdlp.poll() is not None:
            log.error("yt-dlp exited early: %s", _tail(err_log)[-500:])
            return
        time.sleep(1)
    if raw is None:
        _terminate(ytdlp)
        log.error("timeout waiting for live_raw")
        return

    log.info("LIVE raw capture: %s — slicing every %ss", raw.name, chunk_seconds)
    next_start = 0.0
    index = 0
    idle = 0
    last_log = 0.0
    try:
        while not stop_event.is_set():
            try:
                dur = _ffprobe_duration(raw)
            except Exception as exc:  # noqa: BLE001
                log.warning("ffprobe failed: %s", exc)
                dur = 0.0

            if time.time() - last_log > 15:
                log.info(
                    "LIVE buffer=%.1fs next_cut_at=%.1fs raw=%.1fMB ytdlp=%s",
                    dur,
                    next_start + chunk_seconds,
                    raw.stat().st_size / 1e6,
                    "run" if ytdlp.poll() is None else f"exit:{ytdlp.returncode}",
                )
                last_log = time.time()

            if ytdlp.poll() is not None and idle > 8:
                if dur - next_start >= max(20.0, chunk_seconds * 0.35):
                    _cut_chunk(raw, out_dir, index, next_start, dur - next_start, on_chunk)
                break

            # Need a little headroom past the cut end so moov/index can settle
            if dur >= next_start + chunk_seconds + 2.0:
                ok = _cut_chunk(raw, out_dir, index, next_start, float(chunk_seconds), on_chunk)
                if ok:
                    next_start += chunk_seconds
                    index += 1
                    idle = 0
                else:
                    # Fall back to re-encode slice if stream copy fails on growing mp4
                    ok2 = _cut_chunk(
                        raw, out_dir, index, next_start, float(chunk_seconds), on_chunk, reencode=True
                    )
                    if ok2:
                        next_start += chunk_seconds
                        index += 1
                        idle = 0
                    else:
                        time.sleep(3)
            else:
                idle += 1
                time.sleep(2.0)
    except Exception:
        log.exception("LIVE slicer crashed")
    finally:
        _terminate(ytdlp)


def _cut_chunk(
    raw: Path,
    out_dir: Path,
    index: int,
    start: float,
    length: float,
    on_chunk: Callable[[Path], None] | None,
    reencode: bool = False,
) -> bool:
    out = out_dir / f"chunk_{index:04d}.mp4"
    if reencode:
        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{length:.3f}",
            "-i",
            str(raw),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(out),
        ]
    else:
        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{length:.3f}",
            "-i",
            str(raw),
            "-c",
            "copy",
            "-avoid_negative_ts",
            "make_zero",
            str(out),
        ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not out.exists() or out.stat().st_size < 40_000:
        log.warning(
            "chunk cut failed @%.1fs reencode=%s (%s)",
            start,
            reencode,
            (proc.stderr or "")[-240:],
        )
        if out.exists():
            try:
                out.unlink()
            except OSError:
                pass
        return False
    log.info(
        "LIVE chunk ready: %s (%.1f MB) @%.0fs+%.0fs reencode=%s",
        out.name,
        out.stat().st_size / 1e6,
        start,
        length,
        reencode,
    )
    if on_chunk:
        on_chunk(out)
    return True


def _watch_segment_files(
    out_dir: Path,
    on_chunk: Callable[[Path], None] | None,
    stop_event: threading.Event,
    procs: tuple[subprocess.Popen, ...],
) -> None:
    seen: set[str] = set()
    try:
        while not stop_event.is_set():
            chunks = sorted(out_dir.glob("chunk_*.mp4"))
            for ch in chunks[:-1]:
                if ch.name in seen:
                    continue
                time.sleep(0.4)
                try:
                    if ch.stat().st_size < 50_000:
                        continue
                except OSError:
                    continue
                seen.add(ch.name)
                log.info("LIVE chunk ready: %s (%.1f MB)", ch.name, ch.stat().st_size / 1e6)
                if on_chunk:
                    on_chunk(ch)
            if all(p.poll() is not None for p in procs):
                if chunks and chunks[-1].name not in seen:
                    try:
                        ok = chunks[-1].stat().st_size > 50_000
                    except OSError:
                        ok = False
                    if ok:
                        seen.add(chunks[-1].name)
                        if on_chunk:
                            on_chunk(chunks[-1])
                break
            time.sleep(1.0)
    finally:
        for p in procs:
            _terminate(p)


def _tail(path: Path, n: int = 40) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-n:])
    except OSError:
        return ""
