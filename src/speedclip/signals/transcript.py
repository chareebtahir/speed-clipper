"""Word-level transcription via faster-whisper (WhisperX optional).

Supports per-channel language hints (en / hi / auto) and a light model
fallback when LIVE mode is lagging.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.signals.transcript")


def _load_audio_f32(media_path: Path):
    """16 kHz mono float32 via ffmpeg temp WAV (bypasses PyAV; avoids huge pipe hangs)."""
    import subprocess
    import tempfile

    import numpy as np

    wav_path = media_path.with_suffix(".whisper16k.wav")
    if not (wav_path.exists() and wav_path.stat().st_mtime >= media_path.stat().st_mtime):
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(media_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-vn",
            str(wav_path),
        ]
        log.info("Extracting WAV for Whisper: %s", wav_path.name)
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not wav_path.exists():
            raise RuntimeError(f"ffmpeg WAV extract failed: {(proc.stderr or '')[-800:]}")
    else:
        log.info("Reusing Whisper WAV cache: %s", wav_path.name)

    # Read PCM as float32
    import wave

    with wave.open(str(wav_path), "rb") as wf:
        n = wf.getnframes()
        raw = wf.readframes(n)
        # 16-bit PCM from default ffmpeg wav
        if wf.getsampwidth() == 2:
            audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif wf.getsampwidth() == 4:
            audio = np.frombuffer(raw, dtype=np.float32)
        else:
            raise RuntimeError(f"Unsupported WAV sample width: {wf.getsampwidth()}")
    if audio.size == 0:
        raise RuntimeError("empty audio after WAV decode")
    return audio


def resolve_device(preferred: str = "auto") -> str:
    if preferred and preferred != "auto":
        return preferred
    try:
        import torch

        if torch.cuda.is_available():
            torch.zeros(1, device="cuda")
            return "cuda"
    except Exception:
        pass
    return "cpu"


def transcribe(
    media_path: str | Path,
    cfg: dict[str, Any],
    cache_path: Path | None = None,
    language: str | None = None,
    use_light_model: bool = False,
) -> dict[str, Any]:
    """Return {duration, language, segments[{start,end,text,words?}]}."""
    media_path = Path(media_path)
    if cache_path and cache_path.exists() and not use_light_model:
        log.info("Reusing transcript cache %s", cache_path)
        return json.loads(cache_path.read_text(encoding="utf-8"))

    signals = dict(cfg.get("signals") or {})
    if use_light_model:
        signals["whisper_model"] = signals.get("whisper_model_light") or "base"
        log.info("Using light whisper model due to LIVE lag: %s", signals["whisper_model"])

    # Channel language hint: hi / en / None(auto)
    lang = language
    if lang in {"", "auto", "null", "None"}:
        lang = None
    signals["_language"] = lang

    backend = (signals.get("whisper_backend") or "faster-whisper").lower()
    if backend == "whisperx":
        try:
            result = _transcribe_whisperx(media_path, signals)
        except Exception as e:
            log.warning("WhisperX failed (%s); falling back to faster-whisper", e)
            result = _transcribe_faster_whisper(media_path, signals)
    else:
        result = _transcribe_faster_whisper(media_path, signals)

    if cache_path and not use_light_model:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def _transcribe_faster_whisper(media_path: Path, signals: dict[str, Any]) -> dict[str, Any]:
    from faster_whisper import WhisperModel

    local_model = signals.get("whisper_model_path")
    model_name = local_model or signals.get("whisper_model", "large-v3")
    device = resolve_device(signals.get("whisper_device", "auto"))
    # large-v3 on CPU is slow — auto-downgrade unless explicitly forced
    if (
        not local_model
        and device == "cpu"
        and "large" in str(model_name)
        and not signals.get("force_large_on_cpu")
    ):
        log.warning("CPU detected — using whisper 'small' instead of %s (set signals.force_large_on_cpu: true to override)", model_name)
        model_name = "small"
    compute = "float16" if device == "cuda" else "int8"
    language = signals.get("_language")
    log.info("faster-whisper model=%s device=%s language=%s", model_name, device, language or "auto")
    # Retry Hub downloads on transient 429 rate limits
    last_err: Exception | None = None
    model = None
    for attempt in range(1, 6):
        try:
            model = WhisperModel(model_name, device=device, compute_type=compute)
            break
        except Exception as e:
            last_err = e
            msg = str(e)
            if "429" in msg or "Too Many Requests" in msg or "LocalEntryNotFound" in msg:
                wait = min(30 * attempt, 120)
                log.warning("Whisper model load failed (attempt %d/5): %s — retry in %ds", attempt, type(e).__name__, wait)
                import time

                time.sleep(wait)
                continue
            raise
    if model is None:
        raise RuntimeError(f"Failed to load Whisper model {model_name}") from last_err
    # Decode via ffmpeg → numpy float32 to skip PyAV (av.open metadata_errors mismatch)
    audio_input = _load_audio_f32(media_path)
    segments_iter, info = model.transcribe(
        audio_input,
        language=language,
        word_timestamps=True,
        vad_filter=False,
        beam_size=5,
        condition_on_previous_text=False,
    )
    segments = []
    for s in segments_iter:
        words = []
        for w in s.words or []:
            words.append(
                {
                    "word": (w.word or "").strip(),
                    "start": float(w.start),
                    "end": float(w.end),
                }
            )
        segments.append(
            {
                "start": float(s.start),
                "end": float(s.end),
                "text": (s.text or "").strip(),
                "words": words,
            }
        )
    duration = float(getattr(info, "duration", 0.0) or (segments[-1]["end"] if segments else 0.0))
    detected = getattr(info, "language", None) or language or "unknown"
    log.info("Transcript: %d segments, %.0fs, lang=%s", len(segments), duration, detected)
    return {
        "duration": duration,
        "segments": segments,
        "backend": "faster-whisper",
        "language": detected,
        "model": model_name,
    }


def _transcribe_whisperx(media_path: Path, signals: dict[str, Any]) -> dict[str, Any]:
    import whisperx

    device = resolve_device(signals.get("whisper_device", "auto"))
    model_name = signals.get("whisper_model", "large-v3")
    language = signals.get("_language")
    log.info("whisperx model=%s device=%s language=%s", model_name, device, language or "auto")
    model = whisperx.load_model(
        model_name,
        device,
        compute_type="float16" if device == "cuda" else "int8",
        language=language,
    )
    audio = whisperx.load_audio(str(media_path))
    result = model.transcribe(audio, batch_size=8)
    lang = result.get("language") or language or "en"
    align_model, metadata = whisperx.load_align_model(language_code=lang, device=device)
    aligned = whisperx.align(result["segments"], align_model, metadata, audio, device)
    segments = []
    for s in aligned.get("segments", []):
        words = [
            {"word": (w.get("word") or "").strip(), "start": float(w["start"]), "end": float(w["end"])}
            for w in s.get("words", [])
            if "start" in w and "end" in w
        ]
        segments.append(
            {
                "start": float(s["start"]),
                "end": float(s["end"]),
                "text": (s.get("text") or "").strip(),
                "words": words,
            }
        )
    duration = segments[-1]["end"] if segments else 0.0
    return {"duration": duration, "segments": segments, "backend": "whisperx", "language": lang, "model": model_name}


def transcript_text_for_window(transcript: dict[str, Any], start: float, end: float) -> str:
    parts = []
    for s in transcript.get("segments", []):
        if s["end"] < start or s["start"] > end:
            continue
        parts.append(f"[{s['start']:.1f}s] {s['text']}")
    return "\n".join(parts)


def words_in_range(transcript: dict[str, Any], start: float, end: float) -> list[dict[str, Any]]:
    words = []
    for s in transcript.get("segments", []):
        for w in s.get("words") or []:
            if w["end"] < start or w["start"] > end:
                continue
            words.append(w)
        if not s.get("words") and not (s["end"] < start or s["start"] > end):
            words.append({"word": s["text"], "start": s["start"], "end": s["end"]})
    return words
