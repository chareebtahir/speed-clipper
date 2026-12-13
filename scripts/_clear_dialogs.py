import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

# Close Remote Desktop / security warning dialogs that steal focus
for hwnd, title, cls in ui._windows():
    low = title.lower()
    if "remote desktop" in low or "security warning" in low:
        print("closing", hwnd, title)
        ui.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        time.sleep(0.5)
# Cancel stray Open dialogs so we start clean
for hwnd, title, cls in ui._windows():
    if cls == "#32770" and title.lower().strip() in {"open", "open file"}:
        print("cancel open", hwnd)
        ui.user32.PostMessageW(hwnd, 0x0111, 2, 0)  # WM_COMMAND IDCANCEL=2
        time.sleep(0.4)
print("done")
