"""Smoke-test candidate selection + packaging + review without Whisper/Ollama."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from speedclip.config import load_config
from speedclip.package.metadata import generate_packaging
from speedclip.review.queue import decide, enqueue_for_review, list_pending
from speedclip.signals.combine import select_candidates


class FakeLLM:
    def complete_json(self, prompt: str, system: str | None = None):
        if "packaging" in prompt.lower() or "title options" in prompt.lower() or "Create packaging" in prompt:
            return {
                "title_options": ["Speed goes crazy", "Insane reaction", "Chat loses it"],
                "description": "Highlight moment.\n\nClipped from IShowSpeed — used with written permission.\nSource: https://youtube.com/watch?v=x",
                "tags": ["ishowspeed", "shorts", "highlight", "reaction", "viral"],
                "platforms": {
                    "youtube_shorts": {
                        "title": "Speed goes crazy",
                        "description": "Highlight.\n\nClipped from IShowSpeed — used with written permission.\nSource: https://youtube.com/watch?v=x",
                        "tags": ["ishowspeed", "shorts"],
                    },
                    "instagram": {"caption": "Insane", "hashtags": ["speed"]},
                    "tiktok": {"caption": "Insane", "hashtags": ["speed"]},
                    "facebook": {"caption": "Insane", "hashtags": ["speed"]},
                },
            }
        return {
            "clips": [
                {
                    "id": 0,
                    "start_time": 5.0,
                    "end_time": 35.0,
                    "score": 91,
                    "pick_reason": "strong reaction + chat spike",
                    "hook_on_screen": "SPEED LOSES IT",
                }
            ]
        }

    def cost_summary(self):
        return {"provider": "fake", "model": "fake", "calls": 1, "estimated_usd": 0.0}


def test_select_and_review(tmp_path: Path) -> None:
    cfg = {
        "clipping": {
            "candidates_per_stream": 5,
            "keep_top": 3,
            "min_clip_seconds": 20,
            "max_clip_seconds": 60,
        },
        "edit": {"hook_words_min": 3, "hook_words_max": 6},
        "packaging": {"title_options": 3, "platforms": ["youtube_shorts", "instagram", "tiktok", "facebook"]},
    }
    scored = [
        {
            "start": 0,
            "end": 45,
            "suggested_start": 5,
            "score": 0.9,
            "reason": "audio peak",
            "transcript_excerpt": "bro no way that is crazy",
            "signal_scores": {"transcript": 0.7, "audio": 0.9, "chat": 0.8, "visual": 0.4},
        },
        {
            "start": 60,
            "end": 105,
            "suggested_start": 62,
            "score": 0.5,
            "reason": "speech",
            "transcript_excerpt": "okay okay chill",
            "signal_scores": {"transcript": 0.4, "audio": 0.3, "chat": 0.2, "visual": 0.2},
        },
    ]
    llm = FakeLLM()
    clips = select_candidates(scored, llm, cfg)
    assert clips and clips[0]["hook_on_screen"]
    credit = "Clipped from IShowSpeed — used with written permission."
    pack = generate_packaging(clips[0], llm, cfg, "IShowSpeed", credit, "https://youtube.com/watch?v=x")
    assert credit in pack["description"]
    assert len(pack["title_options"]) == 3

    clip_file = tmp_path / "c.mp4"
    clip_file.write_bytes(b"x")
    meta = {
        **clips[0],
        "clip_id": "smoke_01",
        "clip_path": str(clip_file),
        "packaging": pack,
        "viral_score": clips[0].get("viral_score", 90),
    }
    review = tmp_path / "review"
    approved = tmp_path / "approved"
    enqueue_for_review(meta, review, "ishowspeed")
    pending = list_pending(review)
    assert pending
    decide(Path(pending[0]["_meta_path"]), "approve", title_index=0, approved_dir=approved, rejected_dir=tmp_path / "rej")
    assert list(approved.glob("*/smoke_01/meta.json"))


def test_config_loads() -> None:
    cfg = load_config()
    assert cfg.get("dry_run") is True
    assert any(c.get("id") == "ishowspeed" for c in cfg.get("channels", []))


if __name__ == "__main__":
    import tempfile
    from pathlib import Path as P

    test_config_loads()
    with tempfile.TemporaryDirectory() as d:
        test_select_and_review(P(d))
    print("OK")
