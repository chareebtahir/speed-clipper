import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
button = None
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip().lower()
    if item.get("type") == "Button" and name == "close" and item.get("y", 0) > 500 and item.get("w", 0) < 160:
        button = item
print("close", button)
if button:
    s._click_item(button)
    time.sleep(0.8)
state = s.load_state()
state["last"]["url"] = "https://youtube.com/shorts/mIs1Ga0JOZc"
state["last"]["title"] = "Whats your bro? — Bro I understand, God we ain't done like these bro"
s.save_state(state)
print("closed")
