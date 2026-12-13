"""Focus Studio window and report auto_upload PIDs."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _studio_helpers import studio  # noqa: E402


def main() -> None:
    h = studio()
    print("STUDIO", h)
    try:
        from pywinauto import Application

        app = Application(backend="uia").connect(handle=h)
        w = app.window(handle=h)
        w.set_focus()
        print("focused")
    except Exception as e:
        print("focus err", type(e).__name__, e)

    ps = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.CommandLine -match 'auto_upload_on_approve' } | "
            "ForEach-Object { '{0}' -f $_.ProcessId }",
        ],
        capture_output=True,
        text=True,
        errors="replace",
    )
    pids = [x.strip() for x in ps.stdout.splitlines() if x.strip()]
    print("uploaders", pids)


if __name__ == "__main__":
    main()
