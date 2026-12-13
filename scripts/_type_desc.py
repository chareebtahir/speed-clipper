import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

index = sys.argv[1]
hwnd = s.studio_hwnd()
ui.focus(hwnd)
clip = next(item for item in s.unique_approved() if item["clip_id"].startswith(f"F3O5-2fmANE_{index}_"))
desc = ui.find_control(ui.controls(hwnd), "tell viewers about your video", type_name="Edit")
print(desc)
if not desc:
    raise SystemExit(1)
ui.click(desc["x"] + 24, desc["y"] + 18)
time.sleep(0.2)
ui.hotkey(ui.VK_CONTROL, ui.VK_A)
time.sleep(0.05)
ui._tap(ui.VK_DELETE)
ui.paste_text(clip["description"][:4900])
time.sleep(0.4)
print("description pasted")
