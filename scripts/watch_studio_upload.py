"""Upload finished clips through the YouTube Studio tab already open in Chrome.

The other clip job writes meta.json + an mp4 under output/review. This watcher
picks up clips that appear after it starts and publishes them on SPLITPEAK.
It drives the logged-in Chrome window, so leave that window alone while it runs.

Use Chrome profile folder ``Profile 4`` (UI name "areeb zs" / shortcut "Areeb (zs)").
Open Studio first with::

    powershell -File scripts\\open_youtube_studio.ps1
"""
from __future__ import annotations

import argparse
import ctypes
import json
import logging
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.config import load_config, project_root  # noqa: E402

CHANNEL_ID = "UChCQlZueYWjrFKhm4Oetqdw"
UPLOAD_URL = f"https://studio.youtube.com/channel/{CHANNEL_ID}/videos/upload?d=ud"
CHANNEL_URL = f"https://www.youtube.com/channel/{CHANNEL_ID}"
# Chrome User Data folder for profile named "areeb zs" (see scripts/open_youtube_studio.ps1).
CHROME_PROFILE_DIRECTORY = "Profile 4"
PS1 = ROOT / "scripts" / "studio_ui.ps1"

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SendMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, ctypes.c_void_p]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, wintypes.DWORD, ctypes.c_ulonglong]

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
WM_SETTEXT = 0x000C
WM_COMMAND = 0x0111
IDOK = 1
KEYUP = 0x0002
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_A = 0x41
VK_DELETE = 0x2E
VK_L = 0x4C
VK_T = 0x54
VK_V = 0x56
VK_W = 0x57

log = logging.getLogger("studio_upload")


def _text(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def _class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _windows() -> list[tuple[int, str, str]]:
    found: list[tuple[int, str, str]] = []

    def _cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            found.append((int(hwnd), _text(hwnd), _class(hwnd)))
        return True

    cb = WNDENUMPROC(_cb)
    user32.EnumWindows(ctypes.cast(cb, ctypes.c_void_p), 0)
    return found


def youtube_window() -> int:
    studio = []
    youtube = []
    chrome = []
    for hwnd, title, _cls in _windows():
        if "Google Chrome" not in title:
            continue
        low = title.lower()
        # Never treat WhatsApp / Cursor / random tabs as Studio
        if any(bad in low for bad in ("whatsapp", "cursor agents", "0.0.0.4")):
            continue
        if (
            "youtube studio" in low
            or "creator studio" in low
            or "channel content" in low
            or "channel customization" in low
            or "studio.youtube.com" in low
        ):
            studio.append(hwnd)
        elif "youtube" in low:
            youtube.append(hwnd)
        else:
            chrome.append(hwnd)
    if studio:
        return studio[0]
    if youtube:
        return youtube[0]
    if chrome:
        return chrome[0]
    raise RuntimeError(
        "Chrome is not open. Run scripts/open_youtube_studio.ps1 "
        f"(profile {CHROME_PROFILE_DIRECTORY!r} / areeb zs) and leave Studio signed in."
    )


def focus(hwnd: int) -> None:
    user32.keybd_event(VK_MENU, 0, 0, 0)
    user32.keybd_event(VK_MENU, 0, KEYUP, 0)
    fg = user32.GetForegroundWindow()
    fg_thread = user32.GetWindowThreadProcessId(fg, None)
    target_thread = user32.GetWindowThreadProcessId(hwnd, None)
    cur = kernel32.GetCurrentThreadId()
    user32.AttachThreadInput(cur, target_thread, True)
    if fg_thread and fg_thread != target_thread:
        user32.AttachThreadInput(fg_thread, target_thread, True)
    user32.ShowWindow(hwnd, 9)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.AttachThreadInput(cur, target_thread, False)
    if fg_thread and fg_thread != target_thread:
        user32.AttachThreadInput(fg_thread, target_thread, False)
    time.sleep(0.4)


def _tap(vk: int) -> None:
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, KEYUP, 0)


def hotkey(*vks: int) -> None:
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, KEYUP, 0)
    time.sleep(0.15)


def set_clipboard(text: str) -> None:
    tmp = ROOT / "output" / "_clip_paste.txt"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(text, encoding="utf-8")
    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            f"Get-Content -Raw -Encoding UTF8 '{tmp}' | Set-Clipboard",
        ],
        check=True,
        capture_output=True,
    )


def paste_text(text: str) -> None:
    set_clipboard(text)
    hotkey(VK_CONTROL, VK_V)


def chrome_exe() -> Path:
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("chrome.exe")


def open_url(url: str) -> None:
    subprocess.Popen(
        [
            str(chrome_exe()),
            f"--profile-directory={CHROME_PROFILE_DIRECTORY}",
            "--new-tab",
            url,
        ]
    )
    time.sleep(2.5)


def goto(hwnd: int, url: str) -> None:
    focus(hwnd)
    hotkey(VK_CONTROL, VK_L)
    time.sleep(0.2)
    paste_text(url)
    time.sleep(0.2)
    _tap(VK_RETURN)
    time.sleep(1.0)


def click(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.2)


def ui(hwnd: int, action: str, name: str = "") -> dict:
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(PS1),
        "-Hwnd",
        str(hwnd),
        "-Action",
        action,
    ]
    if name:
        cmd.extend(["-Name", name])
    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90
    )
    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError(f"Studio UI helper returned no data: {proc.stderr[-400:]}")
    data = json.loads(raw[raw.find("{") :])
    if not data.get("ok", True):
        raise RuntimeError(data.get("error") or "Studio UI helper failed")
    return data


def invoke_button(hwnd: int, name: str) -> bool:
    """Invoke a Studio button via UI Automation (more reliable than mouse click)."""
    try:
        data = ui(hwnd, "invoke", name)
        log.info("Invoked button %r", data.get("name") or name)
        return True
    except Exception as exc:
        log.info("Invoke %r failed: %s", name, exc)
        return False


def controls(hwnd: int) -> list[dict]:
    items = ui(hwnd, "snapshot").get("items") or []
    if isinstance(items, dict):
        return [items]
    return items


def find_control(items: list[dict], *needles: str, type_name: str | None = None) -> dict | None:
    lowered = [n.lower() for n in needles]
    for item in items:
        name = (item.get("name") or "").lower()
        if type_name and (item.get("type") or "").lower() != type_name.lower():
            continue
        if any(n in name for n in lowered) and item.get("w", 0) > 0 and item.get("h", 0) > 0:
            return item
    return None


def click_control(hwnd: int, *needles: str, type_name: str | None = None, timeout: float = 20) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        item = find_control(controls(hwnd), *needles, type_name=type_name)
        if item:
            focus(hwnd)
            click(item["x"] + item["w"] // 2, item["y"] + max(item["h"] // 2, 1))
            return item
        time.sleep(1.0)
    raise TimeoutError(f"Could not find {needles}")


def fill_control(hwnd: int, item: dict, text: str) -> None:
    focus(hwnd)
    click(item["x"] + min(30, max(item["w"] // 2, 1)), item["y"] + max(item["h"] // 2, 1))
    time.sleep(0.2)
    hotkey(VK_CONTROL, VK_A)
    time.sleep(0.05)
    _tap(VK_DELETE)
    time.sleep(0.05)
    paste_text(text)


def _is_file_picker_title(title: str) -> bool:
    low = (title or "").lower().strip()
    if not low:
        return False
    if any(bad in low for bad in ("remote desktop", "security warning", "credential", "uac")):
        return False
    preferred = {"open", "choose file to upload", "upload", "open file", "select file to upload"}
    if low in preferred:
        return True
    return low.startswith("open ") or "choose file" in low


def file_dialog() -> int | None:
    for hwnd, title, cls in _windows():
        if cls == "#32770" and _is_file_picker_title(title):
            return hwnd
    for hwnd, title, cls in _windows():
        if cls == "#32770" and _is_file_picker_title(title):
            log.info("Found generic dialog hwnd=%s title=%r", hwnd, title)
            return hwnd
    # Chrome sometimes hosts the picker as a top-level window with these titles
    for hwnd, title, cls in _windows():
        low = title.lower()
        if _is_file_picker_title(title) and "chrome" not in low:
            log.info("Found alternate picker hwnd=%s cls=%s title=%r", hwnd, cls, title)
            return hwnd
    return None


def _find_edit(parent: int) -> int:
    combo = user32.FindWindowExW(parent, None, "ComboBoxEx32", None)
    if combo:
        box = user32.FindWindowExW(combo, None, "ComboBox", None)
        if box:
            edit = user32.FindWindowExW(box, None, "Edit", None)
            if edit:
                return int(edit)
    edit = user32.FindWindowExW(parent, None, "Edit", None)
    return int(edit) if edit else 0


def choose_file(path: Path, timeout: float = 25) -> None:
    choose_files([path], timeout=timeout)


def _modern_explorer_picker() -> int | None:
    """Windows 11 sometimes hosts the Open picker as CabinetWClass — not a normal Explorer window."""
    for hwnd, title, cls in _windows():
        low = (title or "").lower().strip()
        # Never treat Chrome tabs or everyday Explorer windows as the upload picker.
        if "remote desktop" in low or "chrome" in low or "google chrome" in low:
            continue
        if "this pc" in low or low in {"file explorer", "downloads", "documents", "videos", "music", "pictures"}:
            continue
        if cls not in {"CabinetWClass", "XamlExplorerHostIslandWindow_WASDK"}:
            continue
        # Only accept explicit Open/upload picker titles
        if low in {"open", "open file", "choose file to upload", "upload"} or low.startswith("open "):
            return hwnd
        if "choose file" in low or "select file" in low:
            return hwnd
    return None


def _dismiss_blocker_dialogs() -> None:
    for hwnd, title, cls in _windows():
        low = title.lower()
        if "remote desktop" in low or "security warning" in low:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE


def choose_files(paths: list[Path], timeout: float = 25) -> None:
    """Hand one or more videos to the Open dialog. Quoted paths select several at once."""
    deadline = time.time() + timeout
    dialog = None
    modern = False
    # Prefer classic #32770 Open dialog; only fall back to modern near the end.
    classic_deadline = time.time() + min(timeout * 0.7, timeout - 2)
    while time.time() < deadline:
        _dismiss_blocker_dialogs()
        dialog = file_dialog()
        if dialog:
            break
        if time.time() >= classic_deadline:
            dialog = _modern_explorer_picker()
            if dialog:
                modern = True
                break
        time.sleep(0.35)
    if not dialog:
        raise TimeoutError("The file picker did not open")
    text = " ".join(f'"{path}"' for path in paths) if len(paths) > 1 else str(paths[0])
    edit = _find_edit(dialog)
    if not edit and modern:
        # Modern picker: focus window and paste into the filename field via Ctrl+L / filename box.
        focus(dialog)
        time.sleep(0.2)
        hotkey(VK_CONTROL, 0x4C)  # Ctrl+L address bar — then type path? Prefer Alt+N filename on classic; modern uses Ctrl+L then Tab.
        # Simpler: Ctrl+V into focused filename after Alt+D / repeated Tab is fragile — use address bar path+filename.
        paste_text(text)
        time.sleep(0.2)
        _tap(VK_RETURN)
        time.sleep(1.0)
        return
    if not edit:
        raise RuntimeError("File picker has no filename box")
    encoded = ctypes.create_unicode_buffer(text)
    user32.SendMessageW(edit, WM_SETTEXT, 0, ctypes.cast(encoded, ctypes.c_void_p))
    time.sleep(0.3)
    user32.SendMessageW(dialog, WM_COMMAND, IDOK, 0)
    time.sleep(1.0)


def wait_youtube_window(timeout: float = 15) -> int:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for hwnd, title, _cls in _windows():
            if "Google Chrome" in title and ("YouTube" in title or "Studio" in title):
                return hwnd
        time.sleep(0.5)
    return youtube_window()


def _try_click_select_files(hwnd: int) -> bool:
    """Activate Select files; return True when the Open dialog appears."""
    focus(hwnd)
    # Prefer InvokePattern — mouse coords often miss Chrome's DPI-scaled surface
    if invoke_button(hwnd, "Select files"):
        time.sleep(1.5)
        if file_dialog():
            return True
    try:
        items = controls(hwnd)
    except Exception as exc:
        log.info("Studio UI snapshot failed: %s", exc)
        return False
    select = find_control(items, "select files")
    if not select:
        return False
    cx = select["x"] + select["w"] // 2
    cy = select["y"] + max(select["h"] // 2, 1)
    log.info("Clicking Select files at (%s,%s)", cx, cy)
    click(cx, cy)
    time.sleep(1.2)
    if file_dialog():
        return True
    click(cx, cy)
    time.sleep(1.2)
    return bool(file_dialog())


def open_picker(hwnd: int) -> int:
    hwnd = youtube_window()
    focus(hwnd)
    title = _text(hwnd)
    if "appeal" in title.lower():
        raise RuntimeError(
            "YouTube Studio opened the channel appeal page instead of the uploader. "
            "This signed-in channel was removed for a Community Guidelines issue, "
            "and the appeal deadline has passed, so Chrome cannot upload."
        )

    # Fast path: upload UI already open with Select files
    if _try_click_select_files(hwnd):
        return hwnd

    # Open upload URL in a new Profile 4 tab (more reliable than address-bar paste)
    log.info("Opening Studio upload URL in Profile 4")
    open_url(UPLOAD_URL)
    time.sleep(4.0)

    deadline = time.time() + 70
    while time.time() < deadline:
        hwnd = youtube_window()
        focus(hwnd)
        if file_dialog():
            return hwnd
        if _try_click_select_files(hwnd):
            return hwnd
        # Create → Upload videos menu path
        try:
            items = controls(hwnd)
            log.info("Studio labels: %s", _labels(items)[:240])
        except Exception:
            items = []
        create = find_control(items, "create")
        if create:
            focus(hwnd)
            click(create["x"] + create["w"] // 2, create["y"] + max(create["h"] // 2, 1))
            time.sleep(0.9)
            if invoke_button(hwnd, "Upload videos") or invoke_button(hwnd, "Upload video"):
                time.sleep(2.0)
            if _try_click_select_files(hwnd):
                return hwnd
        time.sleep(2.0)
    raise TimeoutError(
        f"YouTube Studio upload page did not offer a file picker. Window is {_text(hwnd)!r}"
    )


def _wait_items(hwnd: int, *needles: str, timeout: float = 40) -> list[dict]:
    deadline = time.time() + timeout
    last: list[dict] = []
    while time.time() < deadline:
        try:
            last = controls(hwnd)
        except Exception:
            time.sleep(1)
            continue
        if find_control(last, *needles):
            return last
        time.sleep(1.2)
    raise TimeoutError(f"Timed out waiting for {needles}. Last labels: {_labels(last)}")


def _labels(items: list[dict]) -> str:
    names = [i.get("name", "") for i in items if i.get("name")]
    return " | ".join(names[:25])


def publish_file(hwnd: int, video: Path, title: str, description: str) -> None:
    hwnd = open_picker(hwnd)
    choose_file(video)
    items = _wait_items(hwnd, "add a title", "title", timeout=90)
    title_box = find_control(items, "add a title", "title")
    if not title_box:
        raise RuntimeError("Upload details opened without a title box")
    fill_control(hwnd, title_box, title[:100])
    items = controls(hwnd)
    desc = find_control(items, "tell viewers about your video", "description")
    if desc:
        fill_control(hwnd, desc, description[:5000])
    click_control(hwnd, "no, it's not made for kids", type_name="RadioButton", timeout=20)
    for _ in range(3):
        click_control(hwnd, "next", type_name="Button", timeout=30)
        time.sleep(0.8)
    click_control(hwnd, "public", type_name="RadioButton", timeout=20)
    click_control(hwnd, "publish", type_name="Button", timeout=20)
    _wait_items(hwnd, "video published", "processing", "checks complete", "share your video", timeout=60)


def clip_title(meta: dict) -> str:
    packaging = meta.get("packaging") or {}
    yt = (packaging.get("platforms") or {}).get("youtube_shorts") or {}
    title = yt.get("title") or ""
    if not title:
        options = packaging.get("title_options") or []
        title = options[0] if options else ""
    title = title or meta.get("hook_on_screen") or meta.get("clip_id") or "SPLITPEAK"
    return str(title).replace("\n", " ").strip()[:100]


def clip_description(meta: dict) -> str:
    packaging = meta.get("packaging") or {}
    yt = (packaging.get("platforms") or {}).get("youtube_shorts") or {}
    description = str(yt.get("description") or packaging.get("description") or "").strip()
    tags = yt.get("tags") or packaging.get("tags") or []
    hashes = []
    for tag in tags:
        clean = "".join(ch for ch in str(tag) if ch.isalnum())
        if clean and f"#{clean}".lower() not in description.lower():
            hashes.append(f"#{clean}")
    if "#shorts" not in description.lower():
        hashes.append("#Shorts")
    if hashes:
        description = (description + "\n\n" + " ".join(hashes)).strip()
    credit = str(meta.get("credit_line") or "").strip()
    if credit and credit not in description:
        description = (description + "\n\n" + credit).strip()
    return description[:4900]


def clip_video(meta_path: Path, meta: dict) -> Path | None:
    local = meta_path.parent / Path(str(meta.get("clip_path") or "")).name
    if local.suffix.lower() == ".mp4" and local.exists():
        return local
    for candidate in meta_path.parent.glob("*.mp4"):
        if ".cut." not in candidate.name:
            return candidate
    return None


def scan_ready(root: Path, *folders: str) -> list[tuple[str, Path, Path]]:
    """Scan review and/or approved for uploadable clips."""
    ready = []
    names = folders or ("review",)
    for folder in names:
        base = root / "output" / folder
        if not base.exists():
            continue
        for meta_path in base.glob("*/*/meta.json"):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if meta.get("status") in {"rejected", "uploaded"}:
                continue
            if folder == "approved" and meta.get("status") not in {"approved", None, ""}:
                continue
            video = clip_video(meta_path, meta)
            if not video:
                continue
            clip_id = str(meta.get("clip_id") or meta_path.parent.name)
            ready.append((clip_id, meta_path, video))
    return ready


def stable(path: Path, pause: float = 4.0) -> bool:
    if not path.exists() or path.stat().st_size < 100_000:
        return False
    first = path.stat().st_size
    time.sleep(pause)
    return path.exists() and path.stat().st_size == first


def state_path(root: Path) -> Path:
    return root / "output" / "studio_upload_state.json"


def load_state(root: Path) -> dict:
    path = state_path(root)
    if not path.exists():
        return {"uploaded": [], "skipped_at_start": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(root: Path, state: dict) -> None:
    path = state_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def setup_log(root: Path) -> None:
    logs = root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(logs / "studio_upload.log", encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def probe() -> int:
    hwnd = youtube_window()
    log.info("Using YouTube window %s (%s)", hwnd, _text(hwnd))
    hwnd = open_picker(hwnd)
    log.info("Upload tab is %s", _text(hwnd))
    dialog = file_dialog()
    log.info("File picker opened: %s", bool(dialog))
    if not dialog:
        print("PROBE_FAIL")
        return 1
    _tap(VK_ESCAPE)
    time.sleep(0.4)
    focus(hwnd)
    _tap(VK_ESCAPE)
    time.sleep(0.3)
    try:
        names = _labels(controls(hwnd))
        log.info("Page labels: %s", names)
    except Exception as exc:
        log.warning("Could not snapshot after cancel: %s", exc)
    print("PROBE_OK")
    return 0


def upload_one(meta_path: Path) -> None:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    video = clip_video(meta_path, meta)
    if not video:
        raise FileNotFoundError(f"No mp4 next to {meta_path}")
    title = clip_title(meta)
    description = clip_description(meta)
    hwnd = youtube_window()
    log.info("Uploading %s as %r", video.name, title)
    publish_file(hwnd, video.resolve(), title, description)
    meta["status"] = "uploaded"
    meta["uploaded_via"] = "studio_ui"
    meta["uploaded_title"] = title
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    log.info("Published %s", title)


def watch(root: Path) -> None:
    state = load_state(root)
    uploaded = set(state.get("uploaded") or [])
    skipped = set(state.get("skipped_at_start") or [])
    if not state.get("baselined"):
        for clip_id, _meta, video in scan_ready(root):
            if video.exists() and video.stat().st_size >= 100_000:
                skipped.add(clip_id)
        state["baselined"] = True
        state["skipped_at_start"] = sorted(skipped)
        state["uploaded"] = sorted(uploaded)
        save_state(root, state)
        log.info("Ignoring %d clips already on disk. New clips will be uploaded.", len(skipped))
    log.info("Watching %s for new clips. Chrome will be driven for each upload.", root / "output" / "review")
    while True:
        for clip_id, meta_path, video in scan_ready(root):
            if clip_id in uploaded or clip_id in skipped:
                continue
            if not stable(video):
                log.info("Clip %s is still being written", clip_id)
                continue
            try:
                upload_one(meta_path)
            except Exception as exc:
                log.exception("Upload failed for %s: %s", clip_id, exc)
                fails = state.setdefault("failures", {})
                fails[clip_id] = str(exc)[:500]
                save_state(root, state)
                time.sleep(5)
                continue
            uploaded.add(clip_id)
            state["uploaded"] = sorted(uploaded)
            save_state(root, state)
        time.sleep(8)


def batch_approved(root: Path, limit: int | None = None) -> int:
    """Upload approved clips already on disk (API OAuth fallback)."""
    state = load_state(root)
    uploaded = set(state.get("uploaded") or [])
    ready = scan_ready(root, "approved")
    # Prefer clips not already marked uploaded in studio state
    pending = [(cid, meta, vid) for cid, meta, vid in ready if cid not in uploaded]
    if limit is not None:
        pending = pending[: max(0, limit)]
    log.info("Studio batch: %d approved pending (of %d on disk)", len(pending), len(ready))
    ok = 0
    fail = 0
    for clip_id, meta_path, video in pending:
        if not stable(video, pause=1.0):
            log.warning("Skipping unstable clip %s", clip_id)
            fail += 1
            continue
        try:
            upload_one(meta_path)
        except Exception as exc:
            log.exception("Upload failed for %s: %s", clip_id, exc)
            fails = state.setdefault("failures", {})
            fails[clip_id] = str(exc)[:500]
            save_state(root, state)
            fail += 1
            time.sleep(3)
            continue
        uploaded.add(clip_id)
        state["uploaded"] = sorted(uploaded)
        save_state(root, state)
        ok += 1
        log.info("Batch progress: uploaded=%d failed=%d remaining≈%d", ok, fail, len(pending) - ok - fail)
    log.info("Batch done: uploaded=%d failed=%d", ok, fail)
    return 0 if fail == 0 else 1


def main() -> int:
    root = project_root()
    setup_log(root)
    load_config()
    # Disabled by default — this script pastes the Studio upload URL into Chrome
    # (Ctrl+L / Ctrl+V). Re-enable only when you explicitly want Studio uploads:
    #   set SPEEDCLIP_ALLOW_STUDIO_UPLOAD=1
    allow = (os.environ.get("SPEEDCLIP_ALLOW_STUDIO_UPLOAD") or "").strip().lower()
    if allow not in {"1", "true", "yes"}:
        log.error(
            "Studio upload helper is DISABLED (stops pasting studio.youtube.com upload URL). "
            "Set SPEEDCLIP_ALLOW_STUDIO_UPLOAD=1 to allow it again."
        )
        return 2
    parser = argparse.ArgumentParser(description="Upload new clips through the open YouTube Chrome window")
    parser.add_argument("--probe", action="store_true", help="Open the file picker, then cancel")
    parser.add_argument("--once", type=Path, help="Upload one meta.json and exit")
    parser.add_argument(
        "--batch-approved",
        action="store_true",
        help="Upload all approved clips via Studio UI (titles/descriptions/tags)",
    )
    parser.add_argument("--limit", type=int, default=None, help="Max clips for --batch-approved")
    args = parser.parse_args()
    try:
        if args.probe:
            return probe()
        if args.once:
            upload_one(args.once)
            return 0
        if args.batch_approved:
            return batch_approved(root, limit=args.limit)
        watch(root)
        return 0
    except Exception as exc:
        log.exception("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
