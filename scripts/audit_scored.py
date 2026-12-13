"""Quick audit of scored windows + clip quality heuristics."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
scored = json.loads(
    (ROOT / "data/channels/ishowspeed/work/jJ-zWCw85qA/scored_windows.json").read_text(
        encoding="utf-8"
    )
)
print(f"windows={len(scored)}")
print("--- TOP 20 ---")
for w in scored[:20]:
    excerpt = (w.get("transcript_excerpt") or "").replace("\n", " ")[:90]
    print(
        f"{w.get('score', 0):.3f} {w.get('moment_type'):10} "
        f"{w.get('start', 0):6.1f}-{w.get('end', 0):6.1f} | {w.get('reason', '')[:60]}"
    )
    print(f"    {excerpt}")

# Diversity of top picks
starts = [w["start"] for w in scored[:30]]
print("\nTop30 starts:", starts)
print("Unique moment types top30:", sorted({w.get("moment_type") for w in scored[:30]}))

# Look for Speed reaction keywords in transcript cache
tr = json.loads(
    (ROOT / "data/channels/ishowspeed/work/jJ-zWCw85qA/transcript.json").read_text(
        encoding="utf-8"
    )
)
keywords = ("fuck", "bro", "oh my god", "no way", "serena", "serve", "miss", "speed")
hits = []
for s in tr.get("segments", []):
    text = (s.get("text") or "").lower()
    if any(k in text for k in keywords):
        hits.append((s["start"], s["end"], s.get("text")))
print(f"\nKeyword segments: {len(hits)}")
for h in hits[:40]:
    print(f"  {h[0]:7.1f}-{h[1]:7.1f} {h[2]}")
