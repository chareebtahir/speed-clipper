"""Unit tests for LIVE helpers (no real stream required)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.live.processor import _is_duplicate
from speedclip.live.recorder import resolve_recorder


def test_resolve_recorder():
    r = resolve_recorder("auto")
    assert r in {"streamlink", "yt-dlp"}


def test_dedupe():
    cand = {"start_time": 10.0, "end_time": 40.0}
    emitted = [{"start_time": 12.0, "end_time": 42.0}]
    assert _is_duplicate(cand, emitted, 0.45) is True
    assert _is_duplicate(cand, [{"start_time": 80.0, "end_time": 110.0}], 0.45) is False


if __name__ == "__main__":
    test_resolve_recorder()
    test_dedupe()
    print("OK")
