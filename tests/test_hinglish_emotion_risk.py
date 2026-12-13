"""Tests for Hindi/Hinglish text flags, emotion heuristic, risk, bleep."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.config import enabled_channels, get_channel, load_config
from speedclip.edit.bleep import find_swear_intervals
from speedclip.risk import summarize_flags, warning_text
from speedclip.signals import audio_events, emotion, text_flags
from speedclip.signals.combine import score_windows


SAMPLE = ROOT / "data" / "channels" / "ishowspeed" / "raw" / "sample_local" / "sample_local.mp4"


def test_channels_config():
    cfg = load_config()
    ids = {c["id"] for c in enabled_channels(cfg)}
    assert "ishowspeed" in ids
    assert "duckybhai" in ids
    ducky = get_channel(cfg, "duckybhai")
    assert ducky["language"] == "hi"
    assert ducky["scoring_weights"]["swearing"] >= 0.3
    assert "roman" in (ducky.get("caption_script") or "")


def test_lexicon_hinglish():
    hit = text_flags.flag_window_lexicon("Bhai yeh kya baat ho gayi, madarchod pagal ho gaya")
    assert hit["strong_language"] is True
    assert hit["strong_reaction"] is True
    clean = text_flags.flag_window_lexicon("hello friends welcome back")
    assert clean["strong_language"] is False


def test_risk_summary():
    flags = summarize_flags({"risk_flags": {"strong_language": True, "violence_smashing": True}})
    assert "strong language" in flags
    assert "violence" in flags[1]
    assert "demonetized" in warning_text({}).lower() or "age-restricted" in warning_text({}).lower()


def test_bleep_intervals():
    words = [
        {"word": "hello", "start": 1.0, "end": 1.2},
        {"word": "madarchod", "start": 2.0, "end": 2.4},
        {"word": "bhai", "start": 2.5, "end": 2.7},
    ]
    iv = find_swear_intervals(words, clip_start=0.0, pad_ms=50)
    assert len(iv) == 1
    assert iv[0][0] < 2.0


def test_emotion_and_events_on_sample():
    assert SAMPLE.exists(), f"missing {SAMPLE}"
    cfg = load_config()
    emo = emotion.analyze_emotion(SAMPLE, 45.0, 15.0, 5.0, cfg)
    assert emo["windows"]
    assert emo["backend"] in {"heuristic", "wav2vec2"}
    ev = audio_events.analyze_audio_events(SAMPLE, 45.0, 15.0, 5.0)
    assert ev["windows"]


def test_combine_with_ducky_weights():
    cfg = load_config()
    ducky = get_channel(cfg, "duckybhai")
    transcript = {
        "duration": 45.0,
        "segments": [
            {"start": 0, "end": 8, "text": "bhai madarchod kya scene hai", "words": []},
            {"start": 20, "end": 28, "text": "no way that is crazy", "words": []},
        ],
    }
    scored = score_windows(str(SAMPLE), transcript, None, cfg, channel=ducky, llm=None)
    assert scored
    assert "moment_type" in scored[0]
    assert "risk_flags" in scored[0]
    # Swearing window should surface near top for Ducky weights
    top_texts = " ".join(s.get("transcript_excerpt", "").lower() for s in scored[:3])
    assert "madarchod" in top_texts or scored[0]["score"] >= scored[-1]["score"]


if __name__ == "__main__":
    test_channels_config()
    test_lexicon_hinglish()
    test_risk_summary()
    test_bleep_intervals()
    test_emotion_and_events_on_sample()
    test_combine_with_ducky_weights()
    print("OK")
