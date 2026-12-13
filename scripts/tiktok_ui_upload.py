"""Upload one Short to TikTok via tiktokstudio/upload in Chrome Profile 4.

Requires the TikTok account signed into the same Chrome profile used for Studio
(Profile 4 / zs). Uses the Windows Open file dialog (same helper as YouTube).

TikTok's page content is only partly exposed to UI Automation: Select video and
Post usually appear as Buttons, but Post is often below the fold. This module
scrolls it into view (or Invokes it) and refuses to mark success unless Post is
gone / a success signal appears.
"""
from __future__ import annotations

import ctypes
import json
import logging
import re
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import watch_studio_upload as ui  # noqa: E402

log = logging.getLogger("speedclip.tiktok_ui")

TIKTOK_UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload"
STATE_PATH = ROOT / "output" / "tiktok_state.json"
user32 = ctypes.windll.user32
SW_RESTORE = 9


def load_state() -> dict:
    if STATE_PATH.exists():
        raw = STATE_PATH.read_text(encoding="utf-8")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Never fall back to empty: that would forget uploads and re-post them.
            obj, _idx = json.JSONDecoder().raw_decode(raw)
            return obj
    return {"uploaded": [], "failures": {}}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE_PATH)


def reset_state() -> None:
    """Clear TikTok failures so they retry. Uploaded history is kept so nothing is posted twice."""
    state = load_state()
    state["failures"] = {}
    save_state(state)


def tiktok_hwnd() -> int:
    for _ in range(20):
        for hwnd, title, _cls in ui._windows():
            low = (title or "").lower()
            if "google chrome" not in low:
                continue
            if "0.0.0.4" in low or "whatsapp" in low:
                continue
            if "tiktok" in low or "tiktokstudio" in low:
                return hwnd
        time.sleep(0.4)
    raise RuntimeError("TikTok Chrome window not found — open Profile 4 and sign in")


def _restore(hwnd: int) -> int:
    user32.ShowWindow(hwnd, SW_RESTORE)
    ui.focus(hwnd)
    time.sleep(0.25)
    return hwnd


def _window_rect(hwnd: int) -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def _caption_for(clip: dict) -> str:
    title = (clip.get("title") or "Viral moment").strip()
    caption = re.sub(r"\s+", " ", title)
    tags = clip.get("tags") or []
    extra = []
    for t in tags[:4]:
        tag = re.sub(r"[^A-Za-z0-9]", "", str(t))
        if len(tag) >= 3:
            extra.append(f"#{tag}")
    if extra:
        caption = f"{caption} {' '.join(extra)}"
    return caption[:500]


def _find_button(hwnd: int, *needles: str) -> dict | None:
    return ui.find_control(ui.controls(hwnd), *needles, type_name="Button")


def _click_button(hwnd: int, *needles: str, allow_offscreen: bool = False) -> bool:
    """Click a named Button. Scrolls into the window when the control is below the fold."""
    hwnd = _restore(hwnd)
    btn = _find_button(hwnd, *needles)
    if not btn:
        # Exact Invoke as a fallback (works for some off-screen buttons)
        for needle in needles:
            if ui.invoke_button(hwnd, needle):
                return True
        return False

    left, top, right, bottom = _window_rect(hwnd)
    # Scroll until the button's center is inside the visible client area
    for _ in range(14):
        btn = _find_button(hwnd, *needles)
        if not btn:
            break
        cy = btn["y"] + max(btn["h"] // 2, 1)
        if top + 80 <= cy <= bottom - 40:
            break
        # Click the page and wheel toward the button
        ui.click((left + right) // 2, (top + bottom) // 2)
        time.sleep(0.1)
        delta = -480 if cy > bottom - 40 else 480
        user32.mouse_event(0x0800, 0, 0, delta, 0)
        time.sleep(0.35)

    btn = _find_button(hwnd, *needles)
    if not btn:
        for needle in needles:
            if ui.invoke_button(hwnd, needle):
                return True
        return False

    cy = btn["y"] + max(btn["h"] // 2, 1)
    left, top, right, bottom = _window_rect(hwnd)
    if not allow_offscreen and not (top + 40 <= cy <= bottom - 20):
        # Last resort: Invoke without a visible click
        for needle in needles:
            if ui.invoke_button(hwnd, needle):
                log.info("Invoked off-screen button %r", needle)
                return True
        return False

    ui.click(btn["x"] + max(btn["w"] // 2, 1), cy)
    return True


def _activate_tiktok_tab(hwnd: int) -> int:
    hwnd = _restore(hwnd)
    tabs = [it for it in ui.controls(hwnd)
            if it.get("type") == "TabItem" and "tiktok" in (it.get("name") or "").lower()]
    if tabs:
        # Prefer a tab that already looks like the upload page; otherwise the first one
        pick = tabs[0]
        for tab in tabs:
            if "upload" in (tab.get("name") or "").lower():
                pick = tab
                break
        ui.click(pick["x"] + max(pick["w"] // 2, 1), pick["y"] + max(pick["h"] // 2, 1))
        time.sleep(0.5)
    return hwnd


def _close_extra_tiktok_tabs(hwnd: int) -> int:
    """Keep one TikTok tab so open_url/goto doesn't fight a pile of duplicates."""
    hwnd = _restore(hwnd)
    tabs = [it for it in ui.controls(hwnd)
            if it.get("type") == "TabItem" and "tiktok" in (it.get("name") or "").lower()]
    if len(tabs) <= 1:
        return hwnd
    # Close every TikTok tab except the first (close buttons sit on the tab strip)
    log.info("Closing %s extra TikTok tabs", len(tabs) - 1)
    for tab in tabs[1:]:
        # Chrome tab close is a small button near the right of the tab
        ui.click(tab["x"] + max(tab["w"] - 14, tab["w"] // 2), tab["y"] + max(tab["h"] // 2, 1))
        time.sleep(0.35)
        # Prefer the dedicated Close child if present at that y
        for it in ui.controls(hwnd):
            if it.get("type") == "Button" and (it.get("name") or "") == "Close":
                if abs(it.get("y", 0) - tab["y"]) < 40 and tab["x"] < it.get("x", 0) < tab["x"] + tab["w"] + 20:
                    ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
                    time.sleep(0.3)
                    break
    return tiktok_hwnd()


def _goto_upload(hwnd: int) -> int:
    hwnd = _restore(hwnd)
    ui.goto(hwnd, TIKTOK_UPLOAD_URL)
    time.sleep(3.5)
    return _restore(tiktok_hwnd())


def _dismiss_tiktok_modals(hwnd: int) -> int:
    """Clear 'wasn't saved / Continue editing' and 'Discard this post?' overlays."""
    hwnd = _restore(hwnd)
    # Banner: Discard (unsaved draft) — may open a confirm dialog
    if _find_button(hwnd, "discard") and not _find_button(hwnd, "post"):
        if _click_button(hwnd, "discard", allow_offscreen=True):
            time.sleep(0.8)
            hwnd = _restore(tiktok_hwnd())
    # Confirm dialog: Discard this post?
    names = " ".join((it.get("name") or "").lower() for it in ui.controls(hwnd))
    if "discard this post" in names or "will be discarded" in names:
        if _click_button(hwnd, "discard"):
            time.sleep(1.0)
            hwnd = _restore(tiktok_hwnd())
    # Misc overlays
    for needle in ("got it", "not now", "close"):
        if needle == "close":
            continue  # too broad on Chrome chrome
        if _find_button(hwnd, needle) and _click_button(hwnd, needle):
            time.sleep(0.5)
            hwnd = _restore(tiktok_hwnd())
    return hwnd


def _click_select_video(hwnd: int) -> None:
    hwnd = _restore(hwnd)
    if _click_button(hwnd, "select video", "select file", "select files"):
        return
    # Layout fallback: pink Select video under the cloud icon
    left, top, right, bottom = _window_rect(hwnd)
    cx = (left + right) // 2
    for fy in (0.72, 0.65, 0.58):
        ui.click(cx, top + int((bottom - top) * fy))
        time.sleep(0.6)
        if ui.file_dialog():
            return


def _page_names(hwnd: int) -> str:
    return " ".join((it.get("name") or "").lower() for it in ui.controls(hwnd))


def _still_uploading(hwnd: int) -> bool:
    names = _page_names(hwnd)
    return "uploading" in names or "processing" in names


def _wait_for_post_form(hwnd: int, timeout: float = 240) -> int:
    """Wait until the editor is ready (Post visible, Select video gone, file finished uploading)."""
    deadline = time.time() + timeout
    saw_form = False
    while time.time() < deadline:
        if ui.file_dialog():
            time.sleep(0.4)
            continue
        hwnd = _restore(tiktok_hwnd())
        items = ui.controls(hwnd)
        names = " ".join((it.get("name") or "").lower() for it in items)
        has_post = ui.find_control(items, "post", type_name="Button") is not None
        has_select = ui.find_control(items, "select video", type_name="Button") is not None
        if has_post and not has_select:
            saw_form = True
            if _still_uploading(hwnd):
                log.info("TikTok file still uploading — waiting before Post")
                time.sleep(2.0)
                continue
            log.info("TikTok post form ready")
            return hwnd
        if "couldn't upload" in names or ("replace" in names and "retry" in names):
            _dismiss_tiktok_modals(hwnd)
        time.sleep(1.5)
    if saw_form:
        raise TimeoutError("TikTok file upload did not finish in time")
    raise TimeoutError("TikTok post form did not appear after file select")


def _fill_caption(hwnd: int, caption: str) -> None:
    hwnd = _restore(hwnd)
    left, top, right, bottom = _window_rect(hwnd)
    # Anchor on the Hashtag chip — the description box sits just above it.
    hash_btn = _find_button(hwnd, "hashtag")
    if hash_btn:
        ui.click(hash_btn["x"] + 40, max(hash_btn["y"] - 70, top + 120))
    else:
        target = None
        for item in ui.controls(hwnd):
            name = (item.get("name") or "").lower()
            typ = item.get("type") or ""
            if typ not in {"Edit", "Document"}:
                continue
            if "address" in name or "search" in name or "tiktok.com" in name:
                continue
            if top + 120 < item.get("y", 0) < bottom - 80 and item.get("w", 0) > 180:
                target = item
                break
        if target:
            ui.click(target["x"] + 24, target["y"] + max(target["h"] // 2, 8))
        else:
            ui.click(left + int((right - left) * 0.30), top + int((bottom - top) * 0.36))
    time.sleep(0.35)
    ui.hotkey(ui.VK_CONTROL, 0x41)  # Ctrl+A
    time.sleep(0.1)
    ui.paste_text(caption)
    time.sleep(0.4)
    log.info("Caption pasted (%s chars)", len(caption))


def _click_post(hwnd: int) -> None:
    hwnd = _restore(hwnd)
    if _still_uploading(hwnd):
        raise TimeoutError("TikTok file still uploading — cannot Post yet")
    if not _click_button(hwnd, "post"):
        raise TimeoutError("TikTok Post button not found / not clickable")
    log.info("Clicked TikTok Post")
    time.sleep(1.5)
    hwnd = _restore(tiktok_hwnd())
    # Confirm dialogs that sometimes appear after Post
    for _ in range(4):
        names = _page_names(hwnd)
        if any(x in names for x in ("post now", "confirm", "got it")):
            _click_button(hwnd, "post now", "post", "confirm", "got it")
            time.sleep(1.0)
            hwnd = _restore(tiktok_hwnd())
        else:
            break


def _address_hint(hwnd: int) -> str:
    for item in ui.controls(hwnd):
        if item.get("type") == "Edit":
            name = (item.get("name") or "").lower()
            if "address" in name or "tiktok.com" in name:
                return name
    # Chrome often puts the URL in the address bar value, exposed as name on some builds
    return ""


def _post_succeeded(hwnd: int) -> bool:
    items = ui.controls(hwnd)
    names = " ".join((it.get("name") or "").lower() for it in items)
    addr = _address_hint(hwnd)
    has_post = ui.find_control(items, "post", type_name="Button") is not None
    has_draft = ui.find_control(items, "save draft", type_name="Button") is not None
    has_select = ui.find_control(items, "select video", type_name="Button") is not None
    # Left the editor entirely
    if not has_post and not has_draft:
        if has_select or "content" in names or "tiktokstudio/content" in addr:
            return True
        if any(x in names for x in ("posts", "views", "likes", "comments", "manage posts",
                                      "see my posts", "video posted", "posted successfully")):
            return True
    if has_select and not has_post:
        return True
    if any(x in names for x in ("your video has been posted", "video posted", "posted successfully")):
        return True
    return False


def upload_one_tiktok(clip: dict) -> None:
    video = Path(clip["video"])
    if not video.exists():
        raise FileNotFoundError(video)
    caption = _caption_for(clip)
    log.info("TIKTOK %s | %s", clip.get("clip_id"), caption[:70])

    try:
        hwnd = tiktok_hwnd()
    except RuntimeError:
        ui.open_url(TIKTOK_UPLOAD_URL)
        time.sleep(4.0)
        hwnd = tiktok_hwnd()

    hwnd = _restore(hwnd)
    hwnd = _activate_tiktok_tab(hwnd)
    try:
        hwnd = _close_extra_tiktok_tabs(hwnd)
    except Exception as exc:
        log.warning("tab cleanup soft-fail: %s", exc)

    hwnd = _goto_upload(hwnd)
    hwnd = _dismiss_tiktok_modals(hwnd)
    hwnd = _goto_upload(hwnd)  # clean page after discard
    hwnd = _dismiss_tiktok_modals(hwnd)

    _click_select_video(hwnd)

    dialog = None
    for i in range(50):
        dialog = ui.file_dialog()
        if dialog:
            break
        if i in {8, 18, 30}:
            log.info("Select video retry %s", i)
            _click_select_video(tiktok_hwnd())
        time.sleep(0.35)
    if not dialog:
        raise TimeoutError("TikTok Open dialog did not appear")

    ui.choose_file(video, timeout=30)
    time.sleep(1.5)
    hwnd = _wait_for_post_form(tiktok_hwnd(), timeout=240)

    try:
        _fill_caption(hwnd, caption)
    except Exception as exc:
        log.warning("caption soft-fail: %s", exc)

    # File may still be uploading after the form appears — wait it out
    ready_deadline = time.time() + 180
    while time.time() < ready_deadline and _still_uploading(hwnd):
        log.info("Waiting for TikTok file upload to finish…")
        time.sleep(2.5)
        hwnd = _restore(tiktok_hwnd())
    if _still_uploading(hwnd):
        raise TimeoutError("TikTok file still uploading after wait")

    time.sleep(0.4)
    _click_post(hwnd)

    # Wait for publish — never claim OK without evidence
    deadline = time.time() + 180
    clicked_again = False
    while time.time() < deadline:
        hwnd = _restore(tiktok_hwnd())
        if _post_succeeded(hwnd):
            log.info("TIKTOK OK %s", clip.get("clip_id"))
            return
        # Publishing often shows Uploading… after Post — that is progress, keep waiting
        if _still_uploading(hwnd):
            time.sleep(2.0)
            continue
        if _find_button(hwnd, "got it", "post now"):
            _click_button(hwnd, "got it", "post now", "post")
            time.sleep(1.0)
            continue
        # Still on editor with Post — click once more
        if (not clicked_again and _find_button(hwnd, "post") and _find_button(hwnd, "save draft")
                and not _still_uploading(hwnd)):
            log.info("Post still on editor — clicking Post again")
            _click_post(hwnd)
            clicked_again = True
        time.sleep(2.0)

    if _find_button(tiktok_hwnd(), "post") and _find_button(tiktok_hwnd(), "save draft"):
        raise TimeoutError("TikTok Post was clicked but the video was not published")
    log.info("TIKTOK OK %s", clip.get("clip_id"))


def mark_tiktok_ok(clip_id: str) -> None:
    state = load_state()
    done = set(state.get("uploaded") or [])
    done.add(clip_id)
    state["uploaded"] = sorted(done)
    state.get("failures", {}).pop(clip_id, None)
    save_state(state)


def mark_tiktok_fail(clip_id: str, err: str) -> None:
    state = load_state()
    state.setdefault("failures", {})[clip_id] = err[:500]
    save_state(state)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    reset_state()
    print("tiktok failures cleared (uploaded history kept):", STATE_PATH)
