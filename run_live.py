#!/usr/bin/env python3
"""Start LIVE mode for a channel (rolling chunks → review queue)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from speedclip.live import run_live  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description="Speed Clipper LIVE mode")
    p.add_argument("--channel", default="ishowspeed", help="Channel id from config.yaml (ishowspeed|duckybhai)")
    p.add_argument("--url", default=None, help="Specific livestream / watch URL (chunked capture)")
    p.add_argument("--minutes", type=float, default=None, help="Stop after N minutes (default: until stream ends)")
    p.add_argument("--goal", type=int, default=None, help="Stop after this many Shorts")
    args = p.parse_args()
    summary = run_live(
        channel_id=args.channel,
        duration_minutes=args.minutes,
        live_url=args.url,
        goal=args.goal,
    )
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
