"""Stage test: multi-signal scoring on local sample video (no network/LLM required)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

SAMPLE = ROOT / "data" / "channels" / "ishowspeed" / "raw" / "sample_local" / "sample_local.mp4"


def test_audio_and_visual_windows() -> None:
    from speedclip.signals import audio_energy, visual

    assert SAMPLE.exists(), f"Missing sample video: {SAMPLE}"
    audio = audio_energy.analyze_audio_energy(SAMPLE, window_seconds=15, hop_seconds=5)
    assert audio["windows"], "expected audio windows"
    assert all(0 <= w["score"] <= 1 for w in audio["windows"])
    duration = float(audio["duration"])
    vis = visual.analyze_visual(SAMPLE, duration, window_seconds=15, hop_seconds=5, use_yolo=False)
    assert vis["windows"], "expected visual windows"
    print(f"audio_windows={len(audio['windows'])} visual_windows={len(vis['windows'])} duration={duration:.1f}s")


def test_combine_without_llm() -> None:
    from speedclip.signals.combine import score_windows

    cfg = {
        "clipping": {"window_seconds": 15, "window_hop_seconds": 5},
        "signals": {
            "transcript_weight": 0.3,
            "audio_energy_weight": 0.25,
            "chat_weight": 0.25,
            "visual_weight": 0.2,
            "use_yolo": False,
            "reaction_words": ["LMAO", "NO WAY"],
        },
    }
    # Fake short transcript covering the sample
    transcript = {
        "duration": 45.0,
        "segments": [
            {"start": 0, "end": 5, "text": "hello chat", "words": []},
            {"start": 10, "end": 15, "text": "no way that is crazy!", "words": []},
            {"start": 25, "end": 30, "text": "bro what happened", "words": []},
        ],
    }
    scored = score_windows(str(SAMPLE), transcript, None, cfg)
    assert len(scored) >= 3
    assert scored[0]["score"] >= scored[-1]["score"]
    out = ROOT / "data" / "learning" / "sample_scored.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(scored[:10], indent=2), encoding="utf-8")
    print(f"top_score={scored[0]['score']:.3f} reason={scored[0]['reason']}")


if __name__ == "__main__":
    test_audio_and_visual_windows()
    test_combine_without_llm()
    print("OK")
