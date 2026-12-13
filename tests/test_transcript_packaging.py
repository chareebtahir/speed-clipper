"""Each approved clip must get its own title, description, and tags."""
from __future__ import annotations

import json
from pathlib import Path

from speedclip.package.from_transcript import pack_from_transcript, spoken_lines

ROOT = Path(__file__).resolve().parents[1]


def _unique_metas() -> list[dict]:
    best: dict[tuple, tuple] = {}
    for path in (ROOT / "output" / "approved").glob("*/*/meta.json"):
        meta = json.loads(path.read_text(encoding="utf-8"))
        clip_id = str(meta.get("clip_id") or path.parent.name)
        parts = clip_id.split("_")
        index = parts[-2] if len(parts) >= 3 and parts[-2].isdigit() else "00"
        key = (str(meta.get("channel_id") or ""), str(meta.get("video_id") or ""), index)
        row = (path.stat().st_mtime, meta)
        if key not in best or row[0] > best[key][0]:
            best[key] = row
    return [row[1] for row in best.values()]


def test_titles_come_from_each_transcript():
    metas = _unique_metas()
    assert len(metas) >= 10
    used: dict[str, int] = {}
    packs = []
    with_speech = 0
    for meta in metas:
        pack = pack_from_transcript(meta, used)
        packs.append(pack)
        if spoken_lines(str(meta.get("transcript_excerpt") or "")):
            with_speech += 1
            assert "BHAI DEKHO YE" not in pack["title"]
            assert "Best moment from" not in pack["description"]
            assert pack["quote"][:24].lower() in pack["description"].lower()
        assert len(pack["tags"]) >= 5
        assert pack["title"]
        assert "#Shorts" in pack["title"]
        assert pack["title"].count("#") >= 2
        assert any(ch in pack["title"] for ch in ("🔥", "😂", "😱", "😳"))
        assert len(pack["title"]) <= 100
    titles = [p["title"] for p in packs]
    assert len(set(t.lower() for t in titles)) == len(titles)
    assert with_speech >= 10
    # The old bug put one title on the majority of clips.
    top = max(titles.count(t) for t in set(titles))
    assert top == 1
