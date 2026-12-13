"""Upload all remaining approved Shorts one-by-one with title/description/tags/schedule."""
from __future__ import annotations

import ctypes
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _schedule, _type_fields, _wait_title
from post_next import _close_popups
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]
user32 = ctypes.windll.user32


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dismiss_strays() -> None:
    for hwnd, title, cls in ui._windows():
        low = (title or "").lower()
        if cls == "#32770" and ui._is_file_picker_title(title):
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.15)
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.3)
        if "leave site" in low:
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.2)
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.3)
    dismiss_leave_site()


def ensure_studio() -> int:
    for _ in range(6):
        try:
            return studio()
        except Exception:
            time.sleep(1.0)
    # Open Studio upload page in Profile 4
    chrome = None
    for cand in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe"),
    ):
        if Path(cand).exists():
            chrome = cand
            break
    if chrome:
        subprocess.Popen(
            [chrome, "--profile-directory=Profile 4", ui.UPLOAD_URL],
        )
    else:
        subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ROOT / "scripts" / "open_youtube_studio.ps1"),
            ]
        )
    deadline = time.time() + 55
    while time.time() < deadline:
        try:
            hwnd = studio()
            time.sleep(1.5)
            return hwnd
        except Exception:
            time.sleep(1.0)
    raise RuntimeError("Could not open YouTube Studio Chrome")


def go_upload(hwnd: int) -> int:
    ui.focus(hwnd)
    url = ui.UPLOAD_URL
    ui.set_clipboard(url)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.25)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    time.sleep(0.1)
    ui.paste_text(url)
    time.sleep(0.25)
    ui._tap(ui.VK_RETURN)
    for i in range(45):
        time.sleep(0.8)
        dismiss_leave_site()
        hwnd = studio()
        ui.focus(hwnd)
        try:
            items = ui.controls(hwnd)
        except Exception:
            continue
        title = None
        for item in items:
            if item.get("type") != "Edit":
                continue
            name = (item.get("name") or "").lower()
            y = item.get("y", 0)
            if "add a title" in name and "describes your video" in name and 350 < y < 880:
                title = item
                break
        if title:
            return hwnd
        btn = ui.find_control(items, "select files", type_name="Button")
        if btn and 200 < btn.get("y", 0) < 950:
            return hwnd
        # Create → Upload videos (more reliable than address-bar alone)
        if i in {5, 12, 20, 28}:
            create = ui.find_control(items, "create", type_name="Button")
            if create and create.get("x", 0) > 1400 and 200 < create.get("y", 0) < 400:
                ui.click(create["x"] + 20, create["y"] + create["h"] // 2)
                time.sleep(0.9)
                items = ui.controls(hwnd)
                up = ui.find_control(items, "upload videos") or ui.find_control(
                    items, "upload video"
                )
                if up:
                    ui.click(up["x"] + 20, up["y"] + max(up["h"] // 2, 1))
                    time.sleep(2.0)
    raise TimeoutError("Select files never appeared")


def upload_one(clip: dict, when) -> None:
    dismiss_strays()
    hwnd = ensure_studio()
    ui.focus(hwnd)
    _close_popups(hwnd)

    items = ui.controls(hwnd)
    has_title = False
    btn = ui.find_control(items, "select files", type_name="Button")
    for item in items:
        name = (item.get("name") or "").lower()
        if item.get("type") == "Edit" and "add a title" in name and "describes" in name:
            has_title = True
            break

    # Only navigate if Select files / details are not already open
    if not has_title and not (btn and 200 < btn.get("y", 0) < 950):
        hwnd = go_upload(hwnd)
        items = ui.controls(hwnd)
        btn = ui.find_control(items, "select files", type_name="Button")
        for item in items:
            name = (item.get("name") or "").lower()
            if item.get("type") == "Edit" and "add a title" in name and "describes" in name:
                has_title = True
                break

    if not has_title:
        if not ui.invoke_button(hwnd, "Select files"):
            btn = btn or ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
            if not btn:
                raise TimeoutError("Select files missing")
            ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)

        dialog = None
        for i in range(50):
            dismiss_leave_site()
            dialog = ui.file_dialog()
            if dialog:
                break
            if i in {8, 20}:
                ui.invoke_button(studio(), "Select files")
            time.sleep(0.35)
        if not dialog:
            raise TimeoutError("Open dialog did not appear")
        ui.choose_file(Path(clip["video"]), timeout=30)
        time.sleep(2.5)

    hwnd = studio()
    ui.focus(hwnd)
    # If a previous attempt already reached Visibility, just finish scheduling.
    early = " ".join((it.get("name") or "").lower() for it in ui.controls(hwnd))
    if "schedule as public" in early or (
        "click to expand" in early and any(x in early for x in ("public", "private", "unlisted"))
    ):
        log("resume open Visibility dialog")
        _schedule(hwnd, when)
        _close_popups(hwnd)
        return

    try:
        _wait_title(hwnd)
        _type_fields(hwnd, clip)
    except TimeoutError as exc:
        if "already on Visibility" in str(exc):
            log("details skipped — finishing schedule on open dialog")
            _schedule(studio(), when)
            _close_popups(hwnd)
            return
        raise
    try:
        s._fill_tags(hwnd, clip.get("tags") or [])
    except Exception as exc:
        log(f"tags soft-fail: {exc}")
    for _ in range(6):
        hwnd = studio()
        items = ui.controls(hwnd)
        names = " ".join((it.get("name") or "").lower() for it in items)
        if "click to expand" in names or (
            "schedule" in names and any(x in names for x in ("public", "private", "unlisted"))
        ):
            break
        nxt = None
        for item in items:
            if (
                item.get("type") == "Button"
                and (item.get("name") or "").strip().lower() == "next"
                and 500 < item.get("y", 0) < 920
            ):
                nxt = item
                break
        if not nxt:
            break
        s._click_item(nxt)
        time.sleep(1.2)
    _schedule(hwnd, when)
    _close_popups(hwnd)
    blob = " ".join((it.get("name") or "") for it in ui.controls(studio()))
    from speedclip.dedupe import mark_youtube_paused, youtube_limit_hit

    if youtube_limit_hit(blob):
        mark_youtube_paused(ROOT, blob)
        raise RuntimeError("YouTube daily upload limit reached — pausing YouTube uploads")


def mark_ok(clip: dict, when) -> None:
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    done.add(clip["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
    state.get("failures", {}).pop(clip["clip_id"], None)
    state["skipped"] = [x for x in (state.get("skipped") or []) if x != clip["clip_id"]]
    s.save_state(state)


def mark_fail(clip_id: str, err: str) -> None:
    state = s.load_state()
    state.setdefault("failures", {})[clip_id] = err[:500]
    state.setdefault("skipped", [])
    if clip_id not in state["skipped"]:
        state["skipped"].append(clip_id)
    s.save_state(state)


def main() -> int:
    ui.setup_log(ROOT)
    state = s.load_state()
    state["skipped"] = []
    s.save_state(state)
    ok = fail = 0
    while True:
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        skipped = set(state.get("skipped") or [])
        clips = [
            c
            for c in s.unique_approved()
            if c["clip_id"] not in done and c["clip_id"] not in skipped
        ]
        if not clips:
            log(f"COMPLETE scheduled={len(done)} ok={ok} fail={fail}")
            return 0 if fail == 0 else 1
        clip = clips[0]
        when = s.next_slots(1, state.get("used_slots") or [])[0]
        log(
            f"UPLOAD {len(done)+1}/{len(done)+len(clips)} {clip['clip_id']} | "
            f"{clip['title'][:55]} | {when.strftime('%Y-%m-%d %H:%M')}"
        )
        try:
            upload_one(clip, when)
            mark_ok(clip, when)
            ok += 1
            log(f"OK {clip['title'][:50]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
        except Exception as exc:
            fail += 1
            mark_fail(clip["clip_id"], str(exc))
            log(f"FAIL {clip['clip_id']}: {exc}")
            dismiss_strays()
            try:
                _close_popups(studio())
            except Exception:
                pass
            time.sleep(2)
        time.sleep(1.2)


if __name__ == "__main__":
    raise SystemExit(main())
