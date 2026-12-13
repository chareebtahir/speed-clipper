"""Detect smash/hit, shout, laugh-ish bursts, and sudden silence from audio."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.signals.audio_events")


def analyze_audio_events(
    media_path: str | Path,
    duration: float,
    window_seconds: float,
    hop_seconds: float,
) -> dict[str, Any]:
    import numpy as np

    from .audio_energy import _extract_wav, _rms_fallback

    try:
        import librosa
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "a.wav"
            _extract_wav(Path(media_path), wav)
            y, sr = librosa.load(str(wav), sr=16000, mono=True)
        if duration <= 0:
            duration = float(len(y) / sr)
        hop = 512
        rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=hop)[0]
        onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
        flatness = librosa.feature.spectral_flatness(y=y, hop_length=hop)[0]
        times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
        # Align onset/flatness lengths
        n = min(len(rms), len(onset_env), len(flatness), len(times))
        rms, onset_env, flatness, times = rms[:n], onset_env[:n], flatness[:n], times[:n]
    except Exception as e:
        log.warning("audio events librosa failed (%s); RMS fallback", e)
        y, sr, rms, times, flux = _rms_fallback(Path(media_path))
        onset_env = flux
        flatness = np.zeros_like(rms)
        if duration <= 0:
            duration = float(len(y) / sr) if len(y) else 0.0

    windows = []
    t = 0.0
    while t < duration:
        w_end = min(t + window_seconds, duration)
        mask = (times >= t) & (times < w_end)
        if not np.any(mask):
            t += hop_seconds
            continue
        local_rms = rms[mask]
        local_onset = onset_env[mask]
        local_flat = flatness[mask] if len(flatness) else np.zeros_like(local_rms)
        peak = float(np.percentile(local_rms, 95))
        mean_r = float(np.mean(local_rms))
        onset_peak = float(np.percentile(local_onset, 95))
        silence = float(np.mean(local_rms < (np.percentile(rms, 15) + 1e-9)))
        # Smash/hit: very sharp onset + broadband (flatness)
        smash = onset_peak > np.percentile(onset_env, 90) and peak > np.percentile(rms, 85)
        shout = peak > np.percentile(rms, 90) and mean_r > np.percentile(rms, 70)
        # Laugh-ish: mid energy + rapid onset modulation
        laugh = float(np.std(local_onset)) > np.percentile(onset_env, 75) * 0.5 and mean_r > np.percentile(rms, 40)
        sudden_silence = silence > 0.35 and peak > np.percentile(rms, 60)  # loud then quiet in same window
        score = float(
            0.35 * (1.0 if smash else 0.0)
            + 0.30 * (1.0 if shout else 0.0)
            + 0.20 * (1.0 if laugh else 0.0)
            + 0.15 * (1.0 if sudden_silence else 0.0)
        )
        peak_idx = int(np.argmax(local_onset)) if len(local_onset) else 0
        peak_time = float(times[mask][peak_idx]) if np.any(mask) else t
        windows.append(
            {
                "start": t,
                "end": w_end,
                "smash": bool(smash),
                "shout": bool(shout),
                "laugh": bool(laugh),
                "sudden_silence": bool(sudden_silence),
                "peak_time": peak_time,
                "score": score,
            }
        )
        t += hop_seconds
    return {"windows": windows, "duration": duration}
