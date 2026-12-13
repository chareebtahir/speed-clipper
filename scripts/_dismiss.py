import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
item = ui.find_control(ui.controls(hwnd), "no thanks", type_name="Button")
print("thanks", item)
if item:
    s._click_item(item)
    time.sleep(0.5)
print("done")
