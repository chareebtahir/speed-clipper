import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

hwnd = None
for handle, title, _cls in ui._windows():
    if "YouTube Studio" in title and "Google Chrome" in title:
        hwnd = handle
        break
ui.focus(hwnd)
time.sleep(0.2)
ui.click(690, 486)
time.sleep(0.2)
ui.hotkey(ui.VK_CONTROL, ui.VK_A)
time.sleep(0.1)
ui.hotkey(ui.VK_CONTROL, 0x43)  # C
time.sleep(0.3)
title = subprocess.check_output(
    ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
    text=True,
    encoding="utf-8",
)
out = Path(__file__).resolve().parents[1] / "output" / "copied_title.txt"
out.write_text(title, encoding="utf-8")
print("copied", len(title))
