"""Manually open picker, set classic Open path for clip 33, wait for title."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields, _wait_title
from post_next import _close_popups
from post_one_by_one import main as keep_posting

CLIP = "F3O5-2fmANE_33_f81caa"
clip = next(c for c in s.unique_approved() if c["clip_id"] == CLIP)
video = Path(clip["video"])

# Close RDP
for hwnd, title, cls in ui._windows():
    if "remote desktop" in title.lower():
        ui.user32.PostMessageW(hwnd, 0x0010, 0, 0)
time.sleep(0.5)

hwnd = s.ensure_picker(0)
ui.focus(hwnd)
btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
print("btn", btn)
if not btn:
    raise SystemExit("no select files")
ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
time.sleep(1.5)

# Prefer classic Open; also try File Explorer window
dialog = ui.file_dialog()
modern = None
if not dialog:
    modern = ui._modern_explorer_picker()
print("dialog", dialog, "modern", modern)
target = dialog or modern
if not target:
    # dump windows
    for h, t, c in ui._windows():
        print("win", c, t)
    raise SystemExit("no picker")

# If File Explorer, Alt+D or Ctrl+L then paste full path
ui.user32.SetForegroundWindow(target)
time.sleep(0.3)
# Try filename edit first
edit = ui._find_edit(target)
if edit:
    buf = __import__("ctypes").create_unicode_buffer(str(video))
    ui.user32.SendMessageW(edit, ui.WM_SETTEXT, 0, __import__("ctypes").cast(buf, __import__("ctypes").c_void_p))
    time.sleep(0.2)
    ui.user32.SendMessageW(target, ui.WM_COMMAND, ui.IDOK, 0)
else:
    # Alt+N focuses filename on many pickers; Ctrl+L for address
    ui.hotkey(ui.VK_MENU, 0x4E)  # Alt+N
    time.sleep(0.2)
    ui.paste_text(str(video))
    time.sleep(0.2)
    ui._tap(ui.VK_RETURN)
time.sleep(2.5)

hwnd = s.studio_hwnd()
ui.focus(hwnd)
_wait_title(hwnd)
_type_fields(hwnd, clip)
_advance(hwnd)
state = s.load_state()
when = s.next_slots(1, state.get("used_slots") or [])[0]
_schedule(hwnd, when)
_close_popups(hwnd)
done = set(state.get("scheduled") or [])
done.add(CLIP)
state["scheduled"] = sorted(done)
stamp = when.strftime("%Y-%m-%d %H:%M")
if stamp not in state.setdefault("used_slots", []):
    state["used_slots"].append(stamp)
state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": CLIP}
state.get("failures", {}).pop(CLIP, None)
s.save_state(state)
print("scheduled", stamp)
raise SystemExit(keep_posting())
