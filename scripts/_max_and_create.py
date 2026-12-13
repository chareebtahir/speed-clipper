import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import dismiss_leave_site, studio

# Dismiss stray file picker
user32 = ctypes.windll.user32
for hwnd, title, cls in ui._windows():
    if cls == "#32770" and ui._is_file_picker_title(title):
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.15)
        ui._tap(ui.VK_ESCAPE)
        time.sleep(0.3)

dismiss_leave_site()
hwnd = studio()
ui.focus(hwnd)
time.sleep(0.2)
user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
time.sleep(1.0)
hwnd = studio()
ui.focus(hwnd)
# Create → Upload videos
items = ui.controls(hwnd)
create = None
for item in items:
    name = (item.get("name") or "").strip().lower()
    if item.get("type") == "Button" and name == "create" and item.get("x", 0) > 1200:
        create = item
        break
if create:
    ui.click(create["x"] + 20, create["y"] + create["h"] // 2)
    time.sleep(1.0)
    items = ui.controls(hwnd)
    up = ui.find_control(items, "upload videos") or ui.find_control(items, "upload video")
    if up:
        ui.click(up["x"] + 20, up["y"] + max(up["h"] // 2, 1))
        time.sleep(2.0)
else:
    ui.set_clipboard(ui.UPLOAD_URL)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(ui.UPLOAD_URL)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.0)

hwnd = studio()
btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
print("select_files", bool(btn), (btn or {}).get("y"))
