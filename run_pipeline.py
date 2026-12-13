#!/usr/bin/env python3
"""Main entry: capture → multi-signal clip → review queue → upload → learn."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from speedclip.pipeline import run_pipeline  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Speed Clipper engagement pipeline")
    parser.add_argument(
        "--stages",
        default="capture,clip,upload,learn",
        help="Comma-separated: capture,clip,upload,learn",
    )
    parser.add_argument("--max-videos", type=int, default=1, help="Max videos to clip this run")
    parser.add_argument("--channel", default=None, help="Only this channel id (ishowspeed|duckybhai)")
    parser.add_argument("--dry-run", action="store_true", help="Force DRY_RUN (no YouTube upload)")
    parser.add_argument("--no-dry-run", action="store_true", help="Allow uploads (requires OAuth)")
    args = parser.parse_args()

    if args.dry_run:
        os.environ["DRY_RUN"] = "true"
    if args.no_dry_run:
        os.environ["DRY_RUN"] = "false"

    stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    summary = run_pipeline(stages=stages, max_videos=args.max_videos, channel_id=args.channel)
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
