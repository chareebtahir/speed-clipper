"""Audio energy peaks — shouting, laughter-ish bursts, loud moments via librosa."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.signals.audio")


def analyze_audio_energy(
    media_path: str | Path,
    window_seconds: float = 45.0,
    hop_seconds: float = 15.0,
) -> dict[str, Any]:
    """Return per-window RMS energy + peak flags normalized 0..1."""
    import numpy as np

    path = Path(media_path)
    log.info("Audio energy analysis: %s", path.name)

    # MP4/containers: decode via ffmpeg first (librosa often can't open them on Windows)
    try:
        if path.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}:
            y, sr, rms, times, flux = _rms_via_librosa_wav(path)
        else:
            y, sr, rms, times, flux = _rms_via_librosa_direct(path)
    except Exception as e:
        log.warning("librosa path failed (%s); using soundfile/numpy RMS fallback", e)
        y, sr, rms, times, flux = _rms_fallback(path)

    duration = float(len(y) / sr) if len(y) else float(times[-1] if len(times) else 0.0)

    windows = []
    t = 0.0
    while t < duration:
        w_end = min(t + window_seconds, duration)
        mask = (times >= t) & (times < w_end)
        if not np.any(mask):
            t += hop_seconds
            continue
        local_rms = rms[mask]
        local_flux = flux[mask]
        energy = float(np.mean(local_rms))
        peak = float(np.percentile(local_rms, 95))
        flux_score = float(np.mean(local_flux))
        peak_idx = int(np.argmax(local_rms))
        peak_time = float(times[mask][peak_idx]) if np.any(mask) else t
        windows.append(
            {
                "start": t,
                "end": w_end,
                "energy": energy,
                "peak": peak,
                "flux": flux_score,
                "peak_time": peak_time,
            }
        )
        t += hop_seconds

    if not windows:
        return {"duration": duration, "windows": []}

    energies = np.array([w["energy"] for w in windows], dtype=float)
    peaks = np.array([w["peak"] for w in windows], dtype=float)
    fluxes = np.array([w["flux"] for w in windows], dtype=float)

    def norm(arr: np.ndarray) -> np.ndarray:
        lo, hi = float(np.min(arr)), float(np.max(arr))
        if hi - lo < 1e-9:
            return np.zeros_like(arr)
        return (arr - lo) / (hi - lo)

    e_n, p_n, f_n = norm(energies), norm(peaks), norm(fluxes)
    for i, w in enumerate(windows):
        w["score"] = float(0.45 * e_n[i] + 0.35 * p_n[i] + 0.20 * f_n[i])

    log.info("Audio windows scored: %d", len(windows))
    return {"duration": duration, "windows": windows, "curve": _loudness_curve(rms, times), "curve_step": CURVE_STEP}


CURVE_STEP = 0.5


def _loudness_curve(rms, times) -> list[float]:
    """Mean RMS per 0.5 s bin, scaled so the video's loud moments sit near 1.0."""
    import numpy as np

    if len(rms) == 0:
        return []
    bins = (np.asarray(times) / CURVE_STEP).astype(int)
    n = int(bins.max()) + 1
    sums = np.bincount(bins, weights=np.asarray(rms, dtype=float), minlength=n)
    counts = np.maximum(np.bincount(bins, minlength=n), 1)
    curve = sums / counts
    ref = float(np.percentile(curve, 98)) or 1.0
    return [round(float(v), 3) for v in np.clip(curve / ref, 0.0, 1.5)]


def _extract_wav(path: Path, wav: Path) -> None:
    import subprocess

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(path),
        "-ac", "1", "-ar", "16000",
        str(wav),
    ]
    subprocess.run(cmd, check=True)


def _frame_features(y, sr):
    import librosa
    import numpy as np

    frame_length = int(0.05 * sr)
    hop_length = int(0.025 * sr)
    rms = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length)[0]
    times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop_length)
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop_length))
    flux = np.sqrt(np.sum(np.diff(S, axis=1) ** 2, axis=0))
    flux = np.concatenate([[0.0], flux])
    if len(flux) > len(rms):
        flux = flux[: len(rms)]
    elif len(flux) < len(rms):
        flux = np.pad(flux, (0, len(rms) - len(flux)))
    return y, sr, rms, times, flux


def _rms_via_librosa_direct(path: Path):
    import librosa

    y, sr = librosa.load(str(path), sr=16000, mono=True)
    return _frame_features(y, sr)


def _rms_via_librosa_wav(path: Path):
    import tempfile

    import librosa

    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        _extract_wav(path, wav)
        y, sr = librosa.load(str(wav), sr=16000, mono=True)
    return _frame_features(y, sr)


def _rms_fallback(path: Path):
    """Extract mono audio via ffmpeg + soundfile, compute simple RMS frames."""
    import tempfile

    import numpy as np
    import soundfile as sf

    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        _extract_wav(path, wav)
        y, sr = sf.read(str(wav), dtype="float32")
    if getattr(y, "ndim", 1) > 1:
        y = y.mean(axis=1)
    hop = int(0.025 * sr)
    frame = int(0.05 * sr)
    if hop < 1:
        hop = 1
    rms_list = []
    times_list = []
    for i in range(0, max(1, len(y) - frame), hop):
        chunk = y[i : i + frame]
        rms_list.append(float(np.sqrt(np.mean(chunk ** 2) + 1e-12)))
        times_list.append(i / sr)
    rms = np.array(rms_list, dtype=float) if rms_list else np.array([0.0])
    times = np.array(times_list, dtype=float) if times_list else np.array([0.0])
    flux = np.abs(np.diff(rms, prepend=rms[0]))
    return y, sr, rms, times, flux
