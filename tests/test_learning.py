"""Learning loop unit test — reweight + weekly report without YouTube API."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.learn.analytics import record_performance, reweight_signals, weekly_report


def main() -> int:
    learning = ROOT / "data" / "learning_test"
    if learning.exists():
        for p in learning.rglob("*"):
            if p.is_file():
                p.unlink()
    learning.mkdir(parents=True, exist_ok=True)

    # Seed 22 synthetic performance rows
    for i in range(22):
        meta = {
            "clip_id": f"c{i}",
            "channel_id": "ishowspeed",
            "viral_score": 80 + (i % 10),
            "signal_scores": {
                "transcript": 0.2 + (i % 5) * 0.1,
                "audio": 0.8 if i % 2 == 0 else 0.2,
                "chat": 0.7 if i % 3 == 0 else 0.3,
                "visual": 0.4,
            },
            "hook_on_screen": "SPEED LOSES IT" if i % 2 == 0 else "CHAT GOES NUTS",
            "pick_reason": "test",
        }
        stats = {"views": 1000 + i * 200, "likes": 50 + i * 5, "comments": 10}
        record_performance(learning, meta, stats)

    cfg = {
        "signals": {
            "transcript_weight": 0.3,
            "audio_energy_weight": 0.25,
            "chat_weight": 0.25,
            "visual_weight": 0.2,
        }
    }
    weights = reweight_signals(learning, cfg, min_samples=20)
    assert abs(sum(weights.values()) - 1.0) < 0.05, weights
    assert (learning / "weights.json").exists()

    report = weekly_report(learning)
    assert "Weekly Report" in report
    assert (learning / "weekly_report.md").exists()
    print("OK learning", weights)
    print(report[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
