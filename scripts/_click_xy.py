import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

x, y = int(sys.argv[1]), int(sys.argv[2])
hwnd = s.studio_hwnd()
ui.focus(hwnd)
time.sleep(0.2)
ui.click(x, y)
time.sleep(2)
print("clicked", x, y)
