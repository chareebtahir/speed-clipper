#!/usr/bin/env python3
"""Approve / reject clips in the review queue."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from speedclip.review.cli import run_review_session

if __name__ == "__main__":
    run_review_session()
