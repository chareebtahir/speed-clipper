import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

ui.setup_log(Path(__file__).resolve().parents[1])
hwnd = None
for h, t, _c in ui._windows():
    if "Studio" in t and "Chrome" in t:
        hwnd = h
        break
print("hwnd", hwnd)
if hwnd:
    ui.focus(hwnd)
    ok = ui.invoke_button(hwnd, "Select files")
    print("invoke", ok)
time.sleep(2)
print("ALL WINDOWS:")
for h, t, c in ui._windows():
    print(f"{h} | {c} | {t[:90]}".encode("ascii", "replace").decode())
print("file_dialog", ui.file_dialog())
print("modern", ui._modern_explorer_picker())
# Also EnumWindows with empty titles
import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
found = []


def cb(h, _lp):
    if not user32.IsWindowVisible(h):
        return True
    length = user32.GetWindowTextLengthW(h)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(h, buf, length + 1)
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, cls, 256)
    title = buf.value
    if cls.value in {"#32770", "CabinetWClass", "Chrome_WidgetWin_1"} or "Open" in title or "File" in title:
        found.append((int(h), cls.value, title[:80]))
    return True


user32.EnumWindows(WNDENUMPROC(cb), 0)
print("ENUM interesting:")
for row in found:
    print(row)
