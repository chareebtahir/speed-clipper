"""Keep publishing top Scheduled Short until none remain."""
from __future__ import annotations

import ctypes
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

ROOT = Path(__file__).resolve().parents[1]
ONE = ROOT / "scripts" / "_publish_one.py"


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def count_scheduled() -> int:
    n = 0
    try:
        hwnd = studio()
        ui.focus(hwnd)
        for it in ui.controls(hwnd):
            if (
                it.get("type") == "DataItem"
                and (it.get("name") or "").strip().lower() == "scheduled"
                and 500 < it.get("y", 0) < 1600
                and it.get("x", 0) > 1200
            ):
                n += 1
    except Exception:
        return -1
    return n


def main() -> int:
    ui.setup_log(ROOT)
    ok = fail = 0
    for i in range(90):
        before = count_scheduled()
        log(f"round={i} scheduled={before}")
        if before == 0:
            # scroll then recheck
            try:
                hwnd = studio()
                ui.focus(hwnd)
                ui.user32.SetCursorPos(900, 700)
                for _ in range(6):
                    ui.user32.mouse_event(0x0800, 0, 0, -480, 0)
                    time.sleep(0.1)
                time.sleep(0.5)
                before = count_scheduled()
            except Exception:
                pass
            if before == 0:
                if i > 0 and fail < 3:
                    # one reload check
                    subprocess.run(
                        [sys.executable, "-u", str(ONE)],
                        cwd=str(ROOT),
                        timeout=90,
                    )
                break

        proc = subprocess.run(
            [sys.executable, "-u", str(ONE)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        print(out[-500:], flush=True)
        if "clicked publish" in out or "clicked save" in out or "confirm publish" in out:
            ok += 1
            log(f"OK #{ok}")
        elif "clicked public" in out and "done" in out:
            # public selected but publish may have failed — count soft
            fail += 1
            log("SOFTFAIL public without publish click")
        else:
            fail += 1
            log(f"FAIL #{fail} exit={proc.returncode}")
            if fail >= 8 and ok == 0:
                break
            if fail >= 25:
                break
        time.sleep(1.0)

    log(f"COMPLETE ok={ok} fail={fail} remaining={count_scheduled()}")
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
