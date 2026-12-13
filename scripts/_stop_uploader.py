"""Stop all auto_upload_on_approve python processes."""
from __future__ import annotations

import os
import re
import subprocess


def main() -> None:
    out = subprocess.check_output(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -match 'python' -and $_.CommandLine -match 'auto_upload_on_approve\\.py' } | "
            "ForEach-Object { '{0}`t{1}' -f $_.ProcessId, $_.CommandLine }",
        ],
        text=True,
        errors="replace",
        timeout=30,
    )
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        print("no uploader running")
        return
    for ln in lines:
        pid_s = ln.split("\t", 1)[0].strip()
        if not pid_s.isdigit():
            continue
        pid = int(pid_s)
        try:
            os.kill(pid, 9)
            print(f"stopped {pid}")
        except OSError as exc:
            print(f"fail {pid}: {exc}")

    # verify
    out2 = subprocess.check_output(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -match 'python' -and $_.CommandLine -match 'auto_upload_on_approve\\.py' } | "
            "ForEach-Object { $_.ProcessId }",
        ],
        text=True,
        errors="replace",
        timeout=30,
    )
    left = [x.strip() for x in out2.splitlines() if x.strip()]
    print("remaining:", ", ".join(left) if left else "none")


if __name__ == "__main__":
    main()
