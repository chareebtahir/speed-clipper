"""Create a short synthetic sample clip for local DRY_RUN edit tests (no YouTube)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "channels" / "ishowspeed" / "raw" / "sample_local"
OUT.mkdir(parents=True, exist_ok=True)
VIDEO = OUT / "sample_local.mp4"


def main() -> int:
    # 45s color bars + sine tone — enough for window scoring smoke tests
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", "smptebars=size=1280x720:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=44100",
        "-t", "45",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest",
        str(VIDEO),
    ]
    subprocess.run(cmd, check=True)
    print(VIDEO)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
