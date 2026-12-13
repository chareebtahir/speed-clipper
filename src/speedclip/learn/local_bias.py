"""Learn from clips this PC already approved or rejected.

Approved moment types get a small score boost next time. Rejected ones get a penalty.
No network and no model training — it only reads output/approved and output/rejected.
"""
from __future__ import annotations

import json
from pathlib import Path


def _counts(root: Path) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for bucket in ("approved", "rejected"):
        base = root / "output" / bucket
        if not base.exists():
            continue
        for meta_path in base.glob("*/*/meta.json"):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            kind = str(meta.get("moment_type") or "unknown")
            row = out.setdefault(kind, {"approved": 0, "rejected": 0})
            row[bucket] += 1
    return out


def update_local_bias(root: Path) -> dict[str, float]:
    counts = _counts(root)
    bias: dict[str, float] = {}
    for kind, row in counts.items():
        total = row["approved"] + row["rejected"]
        if total < 8:
            continue
        rate = row["approved"] / total
        # 0.5 is neutral. Each 10 points of approval rate moves the score by 0.02.
        bias[kind] = round((rate - 0.5) * 0.2, 3)
    path = root / "data" / "learning" / "local_bias.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"counts": counts, "bias": bias}, indent=2) + "\n", encoding="utf-8")
    return bias


def moment_bias(root: Path, moment_type: str) -> float:
    path = root / "data" / "learning" / "local_bias.json"
    if not path.exists():
        return 0.0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0.0
    return float((data.get("bias") or {}).get(moment_type) or 0.0)
