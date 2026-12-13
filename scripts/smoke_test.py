#!/usr/bin/env python3
"""Quick environment smoke test for Speed Clipper."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def ok(msg: str) -> None:
    print(f"[OK]  {msg}")


def bad(msg: str) -> None:
    print(f"[MISS] {msg}")


def main() -> int:
    failures = 0

    py = sys.version.split()[0]
    print(f"Python {py}")
    if sys.version_info < (3, 10):
        bad("Need Python 3.10+")
        failures += 1
    else:
        ok("Python version")

    for name in ("ffmpeg", "ffprobe", "ollama"):
        path = shutil.which(name)
        if path:
            ok(f"{name} -> {path}")
        else:
            bad(f"{name} not on PATH")
            failures += 1

    yt = Path(sys.executable).with_name("yt-dlp.exe")
    if yt.exists() or shutil.which("yt-dlp"):
        ok("yt-dlp available")
    else:
        bad("yt-dlp missing (pip install -r requirements.txt)")
        failures += 1

    for mod in ("yaml", "faster_whisper", "cv2", "googleapiclient"):
        try:
            __import__(mod if mod != "cv2" else "cv2")
            ok(f"import {mod}")
        except Exception as e:
            bad(f"import {mod}: {e}")
            failures += 1

    # Ollama reachability (optional at smoke time)
    try:
        import urllib.request

        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as r:
            ok(f"Ollama API reachable ({r.status})")
    except Exception:
        bad("Ollama API not reachable at http://127.0.0.1:11434 (start the app)")
        failures += 1

    cfg = ROOT / "config.yaml"
    if cfg.exists():
        ok(f"config.yaml present")
    else:
        bad("config.yaml missing")
        failures += 1

    print()
    if failures:
        print(f"{failures} issue(s) found. Fix those before a full DRY_RUN.")
        return 1
    print("Environment looks ready. Next: python run_pipeline.py --dry-run")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
