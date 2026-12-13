"""List factory/uploader/hub related PIDs."""
from __future__ import annotations

import subprocess

PAT = r"auto_upload_on_approve|auto_factory_24_7|hub_ui|start_factory|start_auto_upload"


def main() -> None:
    ps = (
        "Get-CimInstance Win32_Process | "
        f"Where-Object {{ $_.CommandLine -match '{PAT}' }} | "
        "ForEach-Object { "
        "'{0}|{1}' -f $_.ProcessId, "
        "($_.CommandLine.Substring(0, [Math]::Min(160, $_.CommandLine.Length))) }"
    )
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        errors="replace",
    )
    print(out.stdout.strip() or "(none)")


if __name__ == "__main__":
    main()
