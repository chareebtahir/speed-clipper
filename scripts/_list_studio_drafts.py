"""List draft / private / abandoned rows on Studio content."""
import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

CONTENT = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/upload"

hwnd = studio()
ui.focus(hwnd)
ctypes.windll.user32.ShowWindow(hwnd, 3)
time.sleep(0.3)
ui.set_clipboard(CONTENT)
ui.hotkey(ui.VK_CONTROL, ui.VK_L)
time.sleep(0.2)
ui.hotkey(ui.VK_CONTROL, ui.VK_A)
ui.paste_text(CONTENT)
ui._tap(ui.VK_RETURN)
time.sleep(3.5)
hwnd = studio()
ui.focus(hwnd)

# Shorts tab if present
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip().lower()
    if item.get("type") == "TabItem" and name == "shorts" and 250 < item.get("y", 0) < 520:
        ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
        time.sleep(1.5)
        break

items = ui.controls(hwnd)
print("WINDOW", next((t for h, t, c in ui._windows() if h == hwnd), "")[:90])
for it in items:
    n = (it.get("name") or "")[:100]
    low = n.lower()
    t = it.get("type")
    y = it.get("y", 0)
    if t in ("DataItem", "Button", "Text", "TabItem") and any(
        k in low
        for k in (
            "draft",
            "edit draft",
            "private",
            "abandoned",
            "delete video",
            "speed",
            "#shorts",
            "select ",
            "processing",
            "visibility",
            "shorts",
            "videos",
        )
    ):
        if 200 < y < 1200 or t == "TabItem":
            print(f"{t:10} y={y:4} {n}")
