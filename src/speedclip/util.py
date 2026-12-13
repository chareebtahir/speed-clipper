"""Shared helpers."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path


def yt_dlp_cmd() -> list[str]:
    """Prefer venv yt-dlp.exe, else `python -m yt_dlp`."""
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    scripts = Path(sys.executable).with_name("yt-dlp.exe")
    if scripts.exists():
        return [str(scripts)]
    return [sys.executable, "-m", "yt_dlp"]
