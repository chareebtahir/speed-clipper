"""Focus any Chrome window and navigate to Studio upload URL."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

URL = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/upload?d=ud"

chromes = []
for h, t, c in ui._windows():
    if "chrome" in (t or "").lower() or c == "Chrome_WidgetWin_1":
        if "cursor agents" in (t or "").lower():
            continue
        chromes.append((h, t or ""))

print("chromes", chromes)
if not chromes:
    raise SystemExit("no chrome")

# Prefer largest / last chrome that isn't empty title weirdness
hwnd = chromes[0][0]
for h, t in chromes:
    if "youtube" in t.lower() or "studio" in t.lower() or "speed clipper" in t.lower():
        hwnd = h
        break

print("using", hwnd)
ui.focus(hwnd)
ui.user32.ShowWindow(hwnd, 3)
time.sleep(0.5)
ui.set_clipboard(URL)
ui.hotkey(ui.VK_CONTROL, ui.VK_L)
time.sleep(0.2)
ui.hotkey(ui.VK_CONTROL, ui.VK_A)
ui.paste_text(URL)
ui._tap(ui.VK_RETURN)
time.sleep(4.0)
for h, t, _ in ui._windows():
    if h == hwnd or "studio" in (t or "").lower() or "channel" in (t or "").lower():
        print("now", h, (t or "")[:100])
