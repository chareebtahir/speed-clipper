import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _seo_channel import KEYWORDS

hwnd = None
for handle, title, _cls in ui._windows():
    if "customization" in title.lower() and "Chrome" in title:
        hwnd = handle
        break
ui.focus(hwnd)
ui.user32.mouse_event.argtypes = [
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_uint,
    __import__("ctypes").c_int,
    __import__("ctypes").c_size_t,
]
ui.user32.SetCursorPos(900, 650)
for step in range(12):
    items = ui.controls(hwnd)
    for item in items:
        name = (item.get("name") or "").lower()
        if item.get("type") == "Edit" and "keyword" in name and 250 < item.get("y", 0) < 820:
            print("found", item)
            ui.fill_control(hwnd, item, KEYWORDS)
            time.sleep(0.2)
            ui._tap(ui.VK_RETURN)
            time.sleep(0.4)
            pub = ui.find_control(ui.controls(hwnd), "publish", type_name="Button")
            if pub:
                ui.click(pub["x"] + pub["w"] // 2, pub["y"] + pub["h"] // 2)
                time.sleep(1.5)
                print("published keywords")
            raise SystemExit(0)
        if "keyword" in name and item.get("type") == "Text":
            print("label", item.get("y"), name[:60])
    ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.25)
print("not found")
Path(r"D:\speed-clipper\output\seo_kw.txt").write_text(
    "\n".join(
        f"{i.get('type')} | {i.get('y')} | {i.get('name')}"
        for i in ui.controls(hwnd)
        if "key" in (i.get("name") or "").lower() or i.get("type") == "Edit"
    ),
    encoding="utf-8",
)
