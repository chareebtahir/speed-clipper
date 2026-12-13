"""Print which toolchain pieces are ready."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def which(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    # Prefer tools next to the active venv interpreter
    local = Path(sys.executable).with_name(name + (".exe" if sys.platform.startswith("win") else ""))
    if local.exists():
        return str(local)
    return "MISSING"


def main() -> int:
    print("python:", sys.version.split()[0], sys.executable)
    for tool in ("git", "ffmpeg", "ffprobe", "ollama", "yt-dlp"):
        print(f"{tool}:", which(tool))
    # try imageio fallback
    try:
        import imageio_ffmpeg

        print("imageio_ffmpeg:", imageio_ffmpeg.get_ffmpeg_exe())
    except Exception as e:
        print("imageio_ffmpeg:", e)
    cfg = ROOT / "config.yaml"
    print("config:", "OK" if cfg.exists() else "MISSING")
    print("client_secret:", (ROOT / "credentials" / "client_secret.json").exists())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
