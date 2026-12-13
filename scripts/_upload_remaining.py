"""Upload all remaining approved clips with current SEO titles (emoji + hashtags)."""
from __future__ import annotations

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


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dismiss_cancel(hwnd: int) -> None:
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "Button" and name == "close" and 550 < item.get("y", 0) < 780:
            # Prefer dialog Close (not browser chrome)
            if 900 < item.get("x", 0) < 1400:
                ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
                time.sleep(0.6)
                return


def ensure_select_files(hwnd: int) -> int:
    ui.focus(hwnd)
    for _ in range(3):
        dismiss_leave_site()
        dismiss_cancel(hwnd)
        items = ui.controls(hwnd)
        btn = ui.find_control(items, "select files", type_name="Button")
        if btn and 200 < btn.get("y", 0) < 950:
            return hwnd
        # Create → Upload videos
        create = None
        for item in items:
            name = (item.get("name") or "").strip().lower()
            if item.get("type") == "Button" and name == "create" and item.get("x", 0) > 1200:
                create = item
                break
        if create:
            ui.click(create["x"] + 20, create["y"] + create["h"] // 2)
            time.sleep(0.9)
            items = ui.controls(hwnd)
            up = ui.find_control(items, "upload videos") or ui.find_control(items, "upload video")
            if up:
                ui.click(up["x"] + 20, up["y"] + max(up["h"] // 2, 1))
                time.sleep(2.0)
                continue
        # Address bar fallback
        ui.set_clipboard(ui.UPLOAD_URL)
        ui.hotkey(ui.VK_CONTROL, ui.VK_L)
        time.sleep(0.2)
        ui.hotkey(ui.VK_CONTROL, ui.VK_A)
        ui.paste_text(ui.UPLOAD_URL)
        ui._tap(ui.VK_RETURN)
        for _i in range(25):
            time.sleep(0.7)
            dismiss_leave_site()
            dismiss_cancel(studio())
            hwnd = studio()
            btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
            if btn and 200 < btn.get("y", 0) < 950:
                return hwnd
    raise TimeoutError("Select files never appeared")


def dump_vis(hwnd: int, tag: str) -> None:
    path = ROOT / "output" / f"vis_{tag}.txt"
    lines = []
    for it in ui.controls(hwnd):
        n = (it.get("name") or "")[:90]
        lines.append(f"{it.get('type'):12} y={it.get('y',0):4} x={it.get('x',0):4} {n}")
    path.write_text("\n".join(lines), encoding="utf-8")
    log(f"dumped {path.name} ({len(lines)} controls)")


def _on_visibility(items: list) -> bool:
    radios = {
        (it.get("name") or "").strip().lower()
        for it in items
        if it.get("type") == "RadioButton" and 300 < it.get("y", 0) < 1100
    }
    return bool(radios & {"public", "private", "unlisted"})


def wait_upload_ready(hwnd: int, timeout: float = 180.0) -> None:
    """Don't leave Details until upload finished enough to schedule."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        hwnd = studio()
        names = " ".join((it.get("name") or "").lower() for it in ui.controls(hwnd))
        if "processing abandoned" in names or "could not be processed" in names:
            raise RuntimeError("YouTube processing abandoned during upload")
        uploading = "uploading" in names and "%" in names
        if not uploading and (
            "upload complete" in names
            or "checks complete" in names
            or "finished processing" in names
            or "hd processing" in names
            or "saved as private" in names
            or "processing will begin" in names
            or "checking" in names
        ):
            return
        # Title form present and no uploading % → likely ready enough
        if "add a title" in names and "uploading" not in names:
            return
        time.sleep(1.2)
    # Soft continue — Studio often allows Next while still processing SD
    log("upload wait timed out; continuing")


def advance_to_visibility(hwnd: int) -> int:
    for _ in range(14):
        hwnd = studio()
        items = ui.controls(hwnd)
        # Prefer Visibility tab whenever it exists
        for item in items:
            name = (item.get("name") or "").strip().lower()
            if item.get("type") == "TabItem" and name == "visibility":
                s._click_item(item)
                time.sleep(1.2)
                hwnd = studio()
                if _on_visibility(ui.controls(hwnd)):
                    return hwnd
        items = ui.controls(hwnd)
        if _on_visibility(items):
            return hwnd
        nxt = None
        for item in items:
            name = (item.get("name") or "").strip().lower()
            # Exact "Next" only — never "Next video" from watch chrome
            if item.get("type") == "Button" and name == "next" and 500 < item.get("y", 0) < 980:
                if item.get("x", 0) > 900:
                    nxt = item
                    break
                if nxt is None:
                    nxt = item
        if not nxt:
            break
        s._click_item(nxt)
        time.sleep(1.6)
    hwnd = studio()
    if not _on_visibility(ui.controls(hwnd)):
        dump_vis(hwnd, "stuck_not_visibility")
        raise TimeoutError("Never reached Visibility step")
    return hwnd


def close_open_upload(hwnd: int) -> None:
    """Close an in-progress upload dialog so the next file starts clean."""
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        y = item.get("y", 0)
        x = item.get("x", 0)
        # Modal X close near top-right of upload card
        if item.get("type") == "Button" and name == "close" and 200 < y < 420 and x > 1500:
            ui.click(x + item.get("w", 20) // 2, y + item.get("h", 20) // 2)
            time.sleep(0.8)
            dismiss_cancel(studio())
            return


def upload_one(clip: dict, when) -> None:
    dismiss_leave_site()
    hwnd = studio()
    ui.focus(hwnd)
    try:
        import ctypes

        ctypes.windll.user32.ShowWindow(hwnd, 3)
        time.sleep(0.35)
        hwnd = studio()
        ui.focus(hwnd)
    except Exception:
        pass
    _close_popups(hwnd)
    dismiss_cancel(hwnd)
    # If a previous draft details form is open, close it first
    items = ui.controls(hwnd)
    for item in items:
        name = (item.get("name") or "").lower()
        if item.get("type") == "Edit" and "add a title" in name and "describes" in name:
            close_open_upload(hwnd)
            time.sleep(0.8)
            break
    hwnd = ensure_select_files(hwnd)

    if not ui.invoke_button(hwnd, "Select files"):
        btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
        if not btn:
            raise TimeoutError("Select files missing")
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)

    dialog = None
    for i in range(55):
        dismiss_leave_site()
        dialog = ui.file_dialog()
        if dialog:
            break
        if i in {10, 22}:
            ui.invoke_button(studio(), "Select files")
        time.sleep(0.35)
    if not dialog:
        raise TimeoutError("Open dialog did not appear")

    ui.choose_file(Path(clip["video"]), timeout=35)
    time.sleep(2.5)
    hwnd = studio()
    ui.focus(hwnd)
    _wait_title(hwnd)
    _type_fields(hwnd, clip)
    wait_upload_ready(hwnd)
    hwnd = advance_to_visibility(hwnd)
    dump_vis(hwnd, "before_schedule")
    try:
        _schedule(hwnd, when)
    except Exception:
        dump_vis(hwnd, "schedule_fail")
        raise
    _close_popups(hwnd)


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
            try:
                dismiss_cancel(studio())
                _close_popups(studio())
            except Exception:
                pass
            time.sleep(2)
        time.sleep(1.0)


if __name__ == "__main__":
    raise SystemExit(main())
