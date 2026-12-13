import ctypes
import time

ctypes.windll.user32.SetProcessDPIAware()
import importlib.util

spec = importlib.util.spec_from_file_location("w", r"D:\speed-clipper\scripts\watch_studio_upload.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
hwnd = 2295328
m.focus(hwnd)
items = m.controls(hwnd)
lines = []
for it in items:
    name = it.get("name") or ""
    kind = it.get("type")
    low = name.lower()
    if kind in {"RadioButton", "Button", "Edit", "CheckBox"} or any(
        key in low for key in ("schedule", "public", "private", "unlisted", "date", "time", "visibility", "publish", "save")
    ):
        lines.append(f"{kind} {it['x']} {it['y']} {name[:100]}")
Path = __import__("pathlib").Path
Path(r"D:\speed-clipper\output\visibility_controls.txt").write_text("\n".join(lines), encoding="utf-8")
print("wrote", len(lines))
