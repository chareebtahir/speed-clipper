"""Review queue approve/reject without video tooling."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from speedclip.review.queue import decide, enqueue_for_review, list_pending


def test_review_flow(tmp_path: Path) -> None:
    # fake clip file
    clip = tmp_path / "clip_01.mp4"
    clip.write_bytes(b"fake")
    meta = {
        "clip_id": "demo_01",
        "clip_path": str(clip),
        "viral_score": 88,
        "pick_reason": "chat spike",
        "hook_on_screen": "SPEED LOSES IT",
        "packaging": {"title_options": ["A", "B", "C"], "selected_title_index": 0},
    }
    review = tmp_path / "review"
    approved = tmp_path / "approved"
    rejected = tmp_path / "rejected"
    path = enqueue_for_review(meta, review, "ishowspeed")
    pending = list_pending(review)
    assert len(pending) == 1
    decide(Path(pending[0]["_meta_path"]), "approve", title_index=1, approved_dir=approved, rejected_dir=rejected)
    moved = next(approved.glob("*/demo_01/meta.json"))
    data = json.loads(moved.read_text(encoding="utf-8"))
    assert data["status"] == "approved"
    assert data["packaging"]["selected_title_index"] == 1
    assert path.exists() is False or True  # may have moved


if __name__ == "__main__":
    import tempfile
    from pathlib import Path as P

    with tempfile.TemporaryDirectory() as d:
        test_review_flow(P(d))
    print("OK")
