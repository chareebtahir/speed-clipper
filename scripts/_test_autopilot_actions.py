import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "control_panel"))
import splitpeak_autopilot as ap  # noqa: E402

# 1. Stop-uploader guard: answering "No" must leave the uploader running.
app = ap.App()
app.settings["auto_restart"] = False
for _ in range(80):
    app.update()
    time.sleep(0.05)
asked = []
ap.messagebox.askyesno = lambda *a, **k: asked.append(a[1][:60]) or False
before = [p["pid"] for p in ap.scan_processes()["uploader"]]
app.stop_service("uploader")
app.stop_everything()
time.sleep(3)
after = [p["pid"] for p in ap.scan_processes()["uploader"]]
print("guard asked:", len(asked), "| uploader untouched:", before == after and bool(after))

# 2. Uploader status text from the real log.
print("status:", ap.uploader_status(ap.DUAL_LOG))

# 3. Start-with-Windows toggle writes the right command, then restore.
had = ap.STARTUP_CMD.exists()
ap.sys.frozen = True
ap.sys.executable = str(ROOT / "SplitPeakAutopilot.exe")
app._set_startup(True)
print("startup cmd:", ap.STARTUP_CMD.read_text().strip().splitlines()[-1])
app._set_startup(had)
print("startup restored:", ap.STARTUP_CMD.exists() == had)
del ap.sys.frozen
app._quit()

# 4. Installer path, dry run (changes nothing).
lines = []
code = ap._stream([str(ap.venv_python()), "-m", "pip", "install", "--dry-run", "--disable-pip-version-check",
                   "-r", str(ROOT / "requirements.txt")], lines.append)
would = [line for line in lines if line.startswith("Would install")]
print("pip dry-run exit", code, "|", would[0][:200] if would else "nothing to install")
