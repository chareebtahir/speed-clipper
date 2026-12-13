import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s

state = s.load_state()
done = set(state.get("scheduled") or [])
clips = s.unique_approved()
left = [c for c in clips if c["clip_id"] not in done]
lines = [
    f"approved {len(clips)}",
    f"marked scheduled {len(done)}",
    f"still to post {len(left)}",
    "",
]
for clip in left[:12]:
    desc = clip["description"].replace("\n", " | ")
    lines.append(clip["clip_id"])
    lines.append("  T " + clip["title"])
    lines.append("  D " + desc[:220])
    lines.append("  tags " + ", ".join(clip["tags"]))
out = Path(__file__).resolve().parents[1] / "output" / "queue_check.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines[:8]))
