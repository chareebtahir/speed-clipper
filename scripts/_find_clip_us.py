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
# clear filters first - click Shorts tab
for item in ui.controls(hwnd):
    name = (item.get("name") or "").strip().lower()
    if item.get("type") == "TabItem" and name.startswith("shorts") and 300 < item.get("y", 0) < 520:
        ui.click(item["x"] + 20, item["y"] + 20)
        time.sleep(1.5)
        break
filt = ui.find_control(ui.controls(hwnd), "filter", type_name="Edit")
for query in ("clip_25", "clip_26", "I can't hear", "Draft"):
    if filt:
        ui.fill_control(hwnd, filt, query)
        time.sleep(1.5)
    hits = []
    for item in ui.controls(hwnd):
        name = item.get("name") or ""
        if 400 < item.get("y", 0) < 900 and any(
            k in name.lower() for k in ("clip_", "clip ", "draft", "edit draft", "i can't hear", "thumbnail")
        ):
            hits.append(f"{item.get('y')} | {name[:100]}")
    print("QUERY", query, flush=True)
    print("\n".join(hits[:12]) or "none", flush=True)
    print("---", flush=True)
