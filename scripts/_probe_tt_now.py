import ctypes
import ctypes.wintypes as w
import sys
from pathlib import Path

from PIL import ImageGrab

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import tiktok_ui_upload as tt  # noqa: E402
import watch_studio_upload as ui  # noqa: E402

u = ctypes.windll.user32
u.SetProcessDPIAware()
hwnd = tt._restore(tt.tiktok_hwnd())
r = w.RECT()
u.GetWindowRect(hwnd, ctypes.byref(r))
print("rect", r.left, r.top, r.right, r.bottom)
ImageGrab.grab((r.left, r.top, r.right, r.bottom)).save(ROOT / "logs" / "tt_now.png")
keys = ("post", "select", "discard", "draft", "upload", "content", "got", "confirm", "publish", "manage", "view")
for it in ui.controls(hwnd):
    n = (it.get("name") or "")
    t = it.get("type") or ""
    low = n.lower()
    if t in {"Button", "Edit", "Document", "Text"} and any(k in low for k in keys):
        print(f"{t:10} y={it.get('y', 0):4} x={it.get('x', 0):4} | {n[:90]}")
print("edits", [(it.get("name") or "")[:60] for it in ui.controls(hwnd) if it.get("type") == "Edit"][:6])
