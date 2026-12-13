import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

hwnd = s.studio_hwnd()
ui.focus(hwnd)
found = []
for _ in range(8):
    for item in ui.controls(hwnd):
        name = item.get("name") or ""
        low = name.lower()
        if "clip" in low or "draft" in low or low.startswith("what ") or "threat" in low:
            row = f"{item.get('y')} | {name}"
            if row not in found:
                found.append(row)
    ui.user32.SetCursorPos(900, 650)
    ui.user32.mouse_event.argtypes = [__import__("ctypes").c_uint, __import__("ctypes").c_uint, __import__("ctypes").c_uint, __import__("ctypes").c_int, __import__("ctypes").c_size_t]
    ui.user32.mouse_event(0x0800, 0, 0, -120, 0)
    time.sleep(0.4)
out = Path(__file__).resolve().parents[1] / "output" / "drafts.txt"
out.write_text("\n".join(found), encoding="utf-8")
print("hits", len(found))
