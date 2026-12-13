"""Dump full content-row UIA near the top of Studio Shorts list."""
import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

hwnd = studio()
ui.focus(hwnd)
ctypes.windll.user32.ShowWindow(hwnd, 3)
time.sleep(0.2)

# Ensure Shorts tab
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip().lower()
    if item.get("type") == "TabItem" and name.startswith("shorts") and 250 < item.get("y", 0) < 520:
        ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
        time.sleep(1.2)
        break

items = ui.controls(hwnd)
# Group by approximate row y buckets
rows = {}
for it in items:
    y = it.get("y", 0)
    if y < 550 or y > 1400:
        continue
    bucket = (y // 20) * 20
    rows.setdefault(bucket, []).append(it)

for bucket in sorted(rows)[:18]:
    print(f"\n=== y~{bucket} ===")
    for it in rows[bucket]:
        n = (it.get("name") or "")[:90]
        print(f"  {it.get('type'):10} x={it.get('x'):4} {n}")
