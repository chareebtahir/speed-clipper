"""Quick status: uploader PIDs, approved count, schedule_state tail."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(r"D:/speed-clipper")


def main() -> None:
    ps = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.CommandLine -match 'auto_upload_on_approve|start_auto_upload|start_factory|watch_studio' } | "
        "ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.CommandLine }"
    )
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        errors="replace",
    )
    print("=== processes ===")
    print(out.stdout.strip() or "(none)")
    if out.stderr.strip():
        print("stderr:", out.stderr.strip()[:500])

    ap = ROOT / "output" / "approved"
    files = list(ap.glob("*")) if ap.exists() else []
    print("approved_files", len(files))

    sp = ROOT / "output" / "schedule_state.json"
    if sp.exists():
        d = json.loads(sp.read_text(encoding="utf-8"))
        print("schedule_state", type(d).__name__, len(d) if hasattr(d, "__len__") else None)
        if isinstance(d, dict):
            for k in list(d)[-5:]:
                v = d[k]
                if isinstance(v, dict):
                    print(k, {x: v.get(x) for x in list(v)[:8]})
                else:
                    print(k, v)
    else:
        print("no schedule_state")


if __name__ == "__main__":
    main()
