#!/usr/bin/env python3
"""Local web UI — full hub (dashboard + review). Prefer hub_ui.py."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from speedclip.hub.web import run_hub
from speedclip.review.web import DEFAULT_HOST, DEFAULT_PORT


def main() -> None:
    parser = argparse.ArgumentParser(description="Speed Clipper Hub + Review UI")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    run_hub(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
