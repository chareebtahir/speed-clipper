"""Stop old uploaders and start YouTube-only Studio uploader."""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

ROOT = Path(r"D:/speed-clipper")
PY = ROOT / ".venv" / "Scripts" / "python.exe"
SCRIPT = ROOT / "scripts" / "dual_upload_on_approve.py"
LOG = ROOT / "logs"
OUT = LOG / "dual_upload_stdout.log"
ERR = LOG / "dual_upload_stderr.log"


def kill_uploaders() -> None:
    out = subprocess.check_output(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -match 'python' -and "
            "($_.CommandLine -match 'auto_upload_on_approve\\.py' -or "
            "$_.CommandLine -match 'dual_upload_on_approve\\.py') } | "
            "ForEach-Object { '{0}' -f $_.ProcessId }",
        ],
        text=True,
        errors="replace",
        timeout=30,
    )
    for line in out.splitlines():
        pid = line.strip()
        if pid.isdigit():
            try:
                os.kill(int(pid), 9)
                print("killed", pid)
            except OSError as exc:
                print("fail", pid, exc)


def main() -> None:
    LOG.mkdir(parents=True, exist_ok=True)
    kill_uploaders()
    time.sleep(1)
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(ROOT / "scripts" / "open_youtube_studio.ps1")],
        check=False,
    )
    time.sleep(3)
    OUT.write_text("", encoding="utf-8")
    ERR.write_text("", encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [
            str(PY if PY.exists() else "python"),
            "-u",
            str(SCRIPT),
            "--poll",
            "20",
            "--idle",
            "90",
            "--platforms",
            "youtube",
        ],
        cwd=str(ROOT),
        env=env,
        stdout=OUT.open("a", encoding="utf-8"),
        stderr=ERR.open("a", encoding="utf-8"),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    print("YOUTUBE-UPLOAD PID", proc.pid)


if __name__ == "__main__":
    main()
