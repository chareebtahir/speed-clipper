"""Stage test: captions + packaging + review (no MediaPipe/Whisper required)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.edit.captions import write_ass
from speedclip.package.metadata import generate_packaging
from speedclip.review.queue import decide, enqueue_for_review, list_pending


class FakeLLM:
    def complete_json(self, prompt: str, system: str | None = None):
        credit = "Clipped from IShowSpeed — used with written permission."
        return {
            "title_options": ["Speed loses it", "Chat explodes", "Insane reaction"],
            "description": f"A wild moment.\n\n{credit}\nSource: https://youtube.com/watch?v=x",
            "tags": ["ishowspeed", "shorts", "reaction", "highlight", "viral"],
            "platforms": {
                "youtube_shorts": {
                    "title": "Speed loses it",
                    "description": f"A wild moment.\n\n{credit}\nSource: https://youtube.com/watch?v=x",
                    "tags": ["ishowspeed", "shorts"],
                },
                "instagram": {"caption": "Insane", "hashtags": ["speed"]},
                "tiktok": {"caption": "Insane", "hashtags": ["speed"]},
                "facebook": {"caption": "Insane", "hashtags": ["speed"]},
            },
        }


def main() -> None:
    words = [
        {"word": "NO", "start": 1.0, "end": 1.2},
        {"word": "WAY", "start": 1.25, "end": 1.5},
        {"word": "BRO", "start": 1.6, "end": 1.9},
    ]
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        ass = write_ass(words, td_path / "c.ass", hook="SPEED LOSES IT", clip_start=0, clip_end=20)
        text = ass.read_text(encoding="utf-8")
        assert "SPEED LOSES IT" in text
        assert "WAY" in text

        credit = "Clipped from IShowSpeed — used with written permission."
        cand = {
            "hook_on_screen": "SPEED LOSES IT",
            "pick_reason": "chat spike",
            "transcript_excerpt": "no way bro",
            "viral_score": 90,
        }
        pack = generate_packaging(cand, FakeLLM(), {"packaging": {"title_options": 3, "platforms": ["youtube_shorts", "instagram", "tiktok", "facebook"]}}, "IShowSpeed", credit, "https://youtube.com/watch?v=x")
        assert credit in pack["description"]
        assert len(pack["title_options"]) == 3

        clip = td_path / "clip.mp4"
        clip.write_bytes(b"fake")
        meta = {**cand, "clip_id": "edit_01", "clip_path": str(clip), "packaging": pack}
        review = td_path / "review"
        approved = td_path / "approved"
        enqueue_for_review(meta, review, "ishowspeed")
        pending = list_pending(review)
        assert pending
        decide(Path(pending[0]["_meta_path"]), "approve", title_index=1, approved_dir=approved, rejected_dir=td_path / "rej")
        moved = next(approved.glob("*/edit_01/meta.json"))
        data = json.loads(moved.read_text(encoding="utf-8"))
        assert data["status"] == "approved"
        assert data["packaging"]["selected_title_index"] == 1
    print("OK")


if __name__ == "__main__":
    main()
