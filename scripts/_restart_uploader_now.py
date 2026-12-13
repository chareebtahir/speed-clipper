"""Kill stale auto_upload processes and start a fresh watcher."""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

ROOT = Path(r"D:/speed-clipper")
PY = ROOT / ".venv" / "Scripts" / "python.exe"
SCRIPT = ROOT / "scripts" / "auto_upload_on_approve.py"
LOG_DIR = ROOT / "logs"
OUT = LOG_DIR / "auto_upload_stdout.log"
ERR = LOG_DIR / "auto_upload_stderr.log"


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    kill = (
        "Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | "
        "Where-Object { $_.CommandLine -and $_.CommandLine -match 'auto_upload_on_approve' } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; "
        "Write-Output ('killed ' + $_.ProcessId) }"
    )
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", kill],
        capture_output=True,
        text=True,
        errors="replace",
    )
    print(r.stdout.strip() or "no prior uploader")
    time.sleep(1.5)

    # Truncate logs so we can see fresh activity clearly
    OUT.write_text("", encoding="utf-8")
    ERR.write_text("", encoding="utf-8")

    env = dict(**{k: v for k, v in __import__("os").environ.items()})
    env["PYTHONPATH"] = str(ROOT / "src")
    env["PYTHONUNBUFFERED"] = "1"

    proc = subprocess.Popen(
        [str(PY if PY.exists() else "python"), "-u", str(SCRIPT), "--poll", "20", "--idle", "90"],
        cwd=str(ROOT),
        env=env,
        stdout=OUT.open("a", encoding="utf-8"),
        stderr=ERR.open("a", encoding="utf-8"),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    print("AUTO-UPLOAD PID", proc.pid)


if __name__ == "__main__":
    main()
