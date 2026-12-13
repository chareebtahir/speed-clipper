import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
time.sleep(0.3)
# maximize
ui.user32.ShowWindow(hwnd, 3)
time.sleep(0.5)
ui.focus(hwnd)
btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
print("btn", btn)
if btn:
    ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
    time.sleep(2)
dialogs = []
for h, t, c in ui._windows():
    if c == "#32770" or t.lower().startswith("open"):
        dialogs.append(f"{h} | {c} | {t}")
print("dialogs", dialogs or "none")
# also list any buttons named select
for item in ui.controls(hwnd):
    name = (item.get("name") or "").lower()
    if "select" in name and item.get("type") == "Button":
        print("select-like", item)
