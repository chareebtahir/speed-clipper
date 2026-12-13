"""Unit tests that don't need video files or network."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from speedclip.edit.captions import write_ass
from speedclip.llm import parse_json_loose
from speedclip.signals.combine import _clamp_hook, _overlap


def test_parse_json_loose():
    assert parse_json_loose('{"a": 1}')["a"] == 1
    assert parse_json_loose('```json\n{"a": 2}\n```')["a"] == 2


def test_overlap():
    a = {"start": 0, "end": 40}
    b = {"start": 20, "end": 60}
    assert _overlap(a, b) > 0.4


def test_clamp_hook():
    cfg = {"edit": {"hook_words_min": 3, "hook_words_max": 6}}
    h = _clamp_hook("wow", cfg)
    assert len(h.split()) >= 3


def test_write_ass(tmp_path):
    words = [
        {"word": "HELLO", "start": 1.0, "end": 1.2},
        {"word": "WORLD", "start": 1.3, "end": 1.6},
    ]
    path = write_ass(words, tmp_path / "t.ass", hook="SPEED LOSES IT", clip_start=0, clip_end=10)
    text = path.read_text(encoding="utf-8")
    assert "SPEED LOSES IT" in text
    assert "HELLO" in text


if __name__ == "__main__":
    test_parse_json_loose()
    test_overlap()
    test_clamp_hook()
    from pathlib import Path as P
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        test_write_ass(P(d))
    print("OK")
