import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from post_next import SHORTS_URL

ui.open_url(SHORTS_URL)
time.sleep(3)
hwnd = s.studio_hwnd()
ui.focus(hwnd)
# clear filter
filt = ui.find_control(ui.controls(hwnd), "filter", type_name="Edit")
if filt:
    ui.click(filt["x"] + 10, filt["y"] + 10)
    time.sleep(0.1)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui._tap(ui.VK_DELETE)
    time.sleep(1)
ui.user32.mouse_event.argtypes = [
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_int,
    __import__("ctypes").c_size_t,
]
ui.user32.SetCursorPos(900, 640)
seen = []
for step in range(15):
    for item in ui.controls(hwnd):
        name = item.get("name") or ""
        if item.get("type") == "DataItem" and 400 < item.get("y", 0) < 900:
            if "draft" in name.lower() or "scheduled" in name.lower() or name.lower().startswith("select "):
                row = f"{item.get('y')} | {name[:120]}"
                if row not in seen:
                    seen.append(row)
    ui.user32.mouse_event(0x0800, 0, 0, -180, 0)
    time.sleep(0.3)
Path(r"D:\speed-clipper\output\vis_list.txt").write_text("\n".join(seen), encoding="utf-8")
print(f"{len(seen)} rows")
print("\n".join(seen[:40]))
