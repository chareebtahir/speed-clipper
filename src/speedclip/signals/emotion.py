"""Speech emotion + event cues (rage, laugh, smash, silence).

Uses Hugging Face wav2vec2 when torch/transformers are installed; otherwise
falls back to librosa heuristics so the pipeline still runs offline/CPU-light.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.signals.emotion")

# Map common classifier labels → our taxonomy
_LABEL_MAP = {
    "angry": "angry",
    "anger": "angry",
    "happy": "funny",
    "happiness": "funny",
    "joy": "funny",
    "sad": "emotional",
    "sadness": "emotional",
    "fear": "anxiety",
    "fearful": "anxiety",
    "disgust": "angry",
    "surprise": "shocking",
    "surprised": "shocking",
    "neutral": "neutral",
    "calm": "neutral",
}


def analyze_emotion(
    media_path: str | Path,
    duration: float,
    window_seconds: float,
    hop_seconds: float,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    sig = cfg.get("signals") or {}
    if not sig.get("emotion_enabled", True):
        return {"available": False, "windows": [], "backend": "disabled"}

    try:
        return _analyze_wav2vec2(media_path, duration, window_seconds, hop_seconds, sig)
    except Exception as e:
        log.warning("wav2vec2 emotion unavailable (%s); using heuristic fallback", e)
        return _analyze_heuristic(media_path, duration, window_seconds, hop_seconds)


def _analyze_wav2vec2(
    media_path: str | Path,
    duration: float,
    window_seconds: float,
    hop_seconds: float,
    sig: dict[str, Any],
) -> dict[str, Any]:
    import numpy as np
    import torch
    import torchaudio
    from transformers import AutoFeatureExtractor, AutoModelForAudioClassification

    model_id = sig.get("emotion_model") or "ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    log.info("Emotion model=%s device=%s", model_id, device)
    extractor = AutoFeatureExtractor.from_pretrained(model_id)
    model = AutoModelForAudioClassification.from_pretrained(model_id).to(device)
    model.eval()

    wav, sr = torchaudio.load(str(media_path))
    if wav.shape[0] > 1:
        wav = wav.mean(dim=0, keepdim=True)
    if sr != 16000:
        wav = torchaudio.functional.resample(wav, sr, 16000)
        sr = 16000
    audio = wav.squeeze(0).numpy()
    if duration <= 0:
        duration = float(len(audio) / sr)

    id2label = {int(k): v for k, v in getattr(model.config, "id2label", {}).items()}
    windows = []
    t = 0.0
    while t < duration:
        w_end = min(t + window_seconds, duration)
        a0, a1 = int(t * sr), int(w_end * sr)
        chunk = audio[a0:a1]
        if len(chunk) < sr // 4:
            t += hop_seconds
            continue
        inputs = extractor(chunk, sampling_rate=sr, return_tensors="pt", padding=True)
        inputs = {k: v.to(device) for k, v in inputs.items()}
        with torch.no_grad():
            logits = model(**inputs).logits
            probs = torch.softmax(logits, dim=-1)[0].cpu().numpy()
        top_i = int(np.argmax(probs))
        raw_label = str(id2label.get(top_i, "neutral")).lower()
        label = _LABEL_MAP.get(raw_label, raw_label)
        conf = float(probs[top_i])
        # Excitement proxy = max(happy, surprise, angry)
        excitement = float(max(probs)) if label in {"funny", "shocking", "angry"} else conf * 0.5
        windows.append(
            {
                "start": t,
                "end": w_end,
                "emotion_label": label,
                "emotion_raw": raw_label,
                "emotion_confidence": conf,
                "excitement": excitement,
                "score": float(0.55 * conf + 0.45 * excitement) if label != "neutral" else conf * 0.2,
            }
        )
        t += hop_seconds
    return {"available": True, "windows": windows, "backend": "wav2vec2", "model": model_id}


def _analyze_heuristic(
    media_path: str | Path,
    duration: float,
    window_seconds: float,
    hop_seconds: float,
) -> dict[str, Any]:
    """Librosa-based proxy: loud+harsh → angry, high flux → funny/shock, soft silence → emotional."""
    import numpy as np

    from .audio_energy import _extract_wav, _rms_fallback

    try:
        import librosa
        import tempfile
        from pathlib import Path as P

        with tempfile.TemporaryDirectory() as td:
            wav = P(td) / "a.wav"
            _extract_wav(P(media_path), wav)
            y, sr = librosa.load(str(wav), sr=16000, mono=True)
        if duration <= 0:
            duration = float(len(y) / sr)
        rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=512)[0]
        zcr = librosa.feature.zero_crossing_rate(y, frame_length=1024, hop_length=512)[0]
        centroid = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=512)[0]
        times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=512)
    except Exception:
        from pathlib import Path as P

        y, sr, rms, times, flux = _rms_fallback(P(media_path))
        zcr = flux
        centroid = rms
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
        r = float(np.mean(rms[mask]))
        z = float(np.mean(zcr[mask]))
        c = float(np.mean(centroid[mask]))
        silence_ratio = float(np.mean(rms[mask] < (np.percentile(rms, 20) + 1e-9)))
        # Heuristic labels
        if r > np.percentile(rms, 85) and z > np.percentile(zcr, 70):
            label, conf = "angry", min(1.0, r * 8)
        elif r > np.percentile(rms, 80) and c > np.percentile(centroid, 75):
            label, conf = "shocking", min(1.0, r * 7)
        elif silence_ratio > 0.45 and r < np.percentile(rms, 40):
            label, conf = "emotional", min(1.0, silence_ratio)
        elif z > np.percentile(zcr, 80):
            label, conf = "funny", min(1.0, z * 5)
        elif r > np.percentile(rms, 70):
            label, conf = "excitement", min(1.0, r * 6)
        else:
            label, conf = "neutral", 0.3
        windows.append(
            {
                "start": t,
                "end": w_end,
                "emotion_label": label,
                "emotion_raw": label,
                "emotion_confidence": float(conf),
                "excitement": float(conf if label != "neutral" else 0.1),
                "silence_ratio": silence_ratio,
                "score": float(conf if label != "neutral" else 0.15),
            }
        )
        t += hop_seconds
    return {"available": True, "windows": windows, "backend": "heuristic"}
