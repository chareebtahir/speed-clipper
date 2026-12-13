"""Drive SplitPeak Autopilot in-process: open every page, screenshot it with PrintWindow
(works while other windows cover it, never steals focus or clicks)."""
import ctypes
import ctypes.wintypes as w
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "control_panel"))
ctypes.windll.shcore.SetProcessDpiAwareness(1)
import splitpeak_autopilot as ap  # noqa: E402

OUT = ROOT / "logs" / "ui_test"
OUT.mkdir(parents=True, exist_ok=True)


def grab(hwnd: int, path: Path) -> None:
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    r = w.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    wd, ht = r.right - r.left, r.bottom - r.top
    hdc = u.GetWindowDC(hwnd)
    mdc = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, wd, ht)
    g.SelectObject(mdc, bmp)
    u.PrintWindow(hwnd, mdc, 2)

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG), ("biPlanes", w.WORD),
                    ("biBitCount", w.WORD), ("biCompression", w.DWORD), ("biSizeImage", w.DWORD),
                    ("biXPelsPerMeter", w.LONG), ("biYPelsPerMeter", w.LONG), ("biClrUsed", w.DWORD),
                    ("biClrImportant", w.DWORD)]
    bih = BIH(ctypes.sizeof(BIH), wd, -ht, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(wd * ht * 4)
    g.GetDIBits(mdc, bmp, 0, ht, buf, ctypes.byref(bih), 0)
    Image.frombuffer("RGBA", (wd, ht), buf, "raw", "BGRA", 0, 1).convert("RGB").save(path)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u.ReleaseDC(hwnd, hdc)


def pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        time.sleep(0.05)


app = ap.App()
app.settings["auto_restart"] = False  # harness must never start jobs on its own
pump(app, 8)
hwnd = int(app.wm_frame(), 16)
pages = sys.argv[1:] or [k for k, _ in app.NAV]
for key in pages:
    app.show(key)
    pump(app, 6 if key == "health" else 2.5)
    grab(hwnd, OUT / f"{key}.png")
    print("shot", key)
    if key == "dashboard":
        page = app.pages[key]
        page.canvas.yview_moveto(1.0)
        pump(app, 1)
        grab(hwnd, OUT / "dashboard_bottom.png")
        page.canvas.yview_moveto(0)
errors = [line for line in (ROOT / "logs" / "control_panel.log").read_text(encoding="utf-8").splitlines()[-40:]
          if "ERROR" in line]
print("recent app errors:", errors[-5:] or "none")
app._quit()
