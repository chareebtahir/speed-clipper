"""24/7 USA Shorts factory — no LLM/AI ranking.

Loops forever over enabled US creators (IShowSpeed, MrBeast, Kai Cenat):
  download next VOD → signal-score clip → enqueue review → sleep → repeat.

Uses SPEEDCLIP_FAST_LLM + FAST_REFRAME only (Whisper tiny + audio energy).
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ["SPEEDCLIP_FAST_REFRAME"] = "1"
os.environ["SPEEDCLIP_FAST_LLM"] = "1"
os.environ["DRY_RUN"] = "true"
# Hard-disable any LLM calls
os.environ["SPEEDCLIP_NO_LLM"] = "1"
# Shorts go straight to approved (phone gallery) unless the control panel turns it off
os.environ.setdefault("SPEEDCLIP_AUTO_APPROVE", "1")


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


CYCLE_TARGET = _env_int("SPEEDCLIP_FACTORY_TARGET", 60)
CYCLE_MAX_VIDEOS = _env_int("SPEEDCLIP_FACTORY_MAX_VIDEOS", 3)
CYCLE_SLEEP_SECONDS = _env_int("SPEEDCLIP_FACTORY_SLEEP", 180)

from speedclip.config import enabled_channels, load_config, project_root  # noqa: E402
from speedclip.hub.progress import write_progress  # noqa: E402
from speedclip.logging_setup import setup_logging  # noqa: E402
from speedclip.retention import cleanup_raw  # noqa: E402

log = logging.getLogger("speedclip.factory24")

USA_ONLY = ("ishowspeed", "mrbeast", "kaicenat")


def _run_overnight(channel_id: str, target: int, max_videos: int) -> int:
    py = str(ROOT / ".venv" / "Scripts" / "python.exe")
    if not Path(py).exists():
        py = sys.executable
    cmd = [
        py,
        "-u",
        str(ROOT / "scripts" / "overnight_batch.py"),
        "--channel",
        channel_id,
        "--target",
        str(target),
        "--max-videos",
        str(max_videos),
        "--workers",
        "1",
        "--skip-llm-packaging",
    ]
    log.info("CYCLE start channel=%s target=%s max_videos=%s", channel_id, target, max_videos)
    write_progress(
        project_root(),
        active=True,
        stage="rendering",
        channel=channel_id,
        goal=target,
        message=f"24/7 factory (no AI) — clipping {channel_id}",
        error="",
    )
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        env={
            **os.environ,
            "SPEEDCLIP_FAST_REFRAME": "1",
            "SPEEDCLIP_FAST_LLM": "1",
            "SPEEDCLIP_AUTO_APPROVE": os.environ["SPEEDCLIP_AUTO_APPROVE"],
            "DRY_RUN": "true",
            "PYTHONPATH": str(ROOT / "src"),
            "PYTHONUNBUFFERED": "1",
        },
        check=False,
    )
    return int(proc.returncode or 0)


def _acquire_lock(root: Path) -> object | None:
    """Single-instance lock. Returns open handle, or None if another factory owns it."""
    lock_path = root / "logs" / "factory24.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fh = open(lock_path, "a+", encoding="utf-8")
        if sys.platform == "win32":
            import msvcrt

            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                fh.close()
                return None
        else:
            import fcntl

            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                fh.close()
                return None
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        return fh
    except OSError:
        return None


def main() -> int:
    cfg = load_config()
    # Force no-AI packaging path
    cfg.setdefault("llm", {})["provider"] = "none"
    root = project_root()
    setup_logging(root / "logs", name="speedclip_factory24")

    lock = _acquire_lock(root)
    if lock is None:
        log.error("Another factory instance is already running — exit")
        return 2

    log.info(
        "24/7 factory ON | newest-only | no AI | target=%s max_videos=%s sleep=%ss",
        CYCLE_TARGET,
        CYCLE_MAX_VIDEOS,
        CYCLE_SLEEP_SECONDS,
    )
    cycle = 0
    while True:
        cycle += 1
        # Re-read config every cycle so channel on/off changes apply without a restart
        try:
            cfg = load_config()
        except Exception as exc:  # noqa: BLE001
            log.warning("config reload failed, keeping previous: %s", exc)
        channels = [c for c in enabled_channels(cfg) if c.get("id")]
        if not channels:
            channels = [{"id": x} for x in USA_ONLY]
        log.info("CYCLE %s channels=%s", cycle, [c["id"] for c in channels])
        try:
            cleanup_raw(root, max_age_hours=float((cfg.get("retention") or {}).get("raw_max_age_hours") or 48))
        except Exception as exc:  # noqa: BLE001
            log.warning("retention: %s", exc)

        for ch in channels:
            cid = ch["id"]
            # Deeper lookback (config) — never re-clip done VODs; grab more each pass
            try:
                rc = _run_overnight(cid, target=CYCLE_TARGET, max_videos=CYCLE_MAX_VIDEOS)
                log.info("CYCLE %s channel=%s exit=%s", cycle, cid, rc)
            except Exception:
                log.exception("channel %s failed", cid)

        write_progress(
            root,
            active=True,
            stage="idle",
            message=f"24/7 factory resting after cycle {cycle} — next pass in {CYCLE_SLEEP_SECONDS}s",
            goal=0,
            error="",
        )
        log.info("Sleeping %ss before cycle %s", CYCLE_SLEEP_SECONDS, cycle + 1)
        time.sleep(CYCLE_SLEEP_SECONDS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
