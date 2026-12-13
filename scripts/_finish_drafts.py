"""Open each uploaded draft, give it its own title and description, and schedule it."""
from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui

JOBS = [
    ("05", "clip 05", "2026-11-22T13:00:00"),
    ("06", "clip 06", "2026-11-22T14:00:00"),
    ("07", "What was that", "2026-11-22T15:00:00"),
]


def _wheel(notches: int) -> None:
    ui.user32.mouse_event.argtypes = [
        __import__("ctypes").c_uint,
        __import__("ctypes").c_uint,
        __import__("ctypes").c_uint,
        __import__("ctypes").c_int,
        __import__("ctypes").c_size_t,
    ]
    ui.user32.SetCursorPos(900, 620)
    ui.user32.mouse_event(0x0800, 0, 0, 120 * notches, 0)
    time.sleep(0.25)


def _open_draft(hwnd: int, label: str) -> None:
    ui.focus(hwnd)
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "TabItem" and name == "shorts" and 250 < item.get("y", 0) < 520:
            s._click_item(item)
            time.sleep(1.0)
            break
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "Button" and name == "close" and item.get("y", 0) > 500 and item.get("w", 0) < 160:
            s._click_item(item)
            time.sleep(0.6)
            break
    for _ in range(24):
        row = None
        for item in ui.controls(hwnd):
            name = (item.get("name") or "").lower()
            if name.startswith("video thumbnail:") and label.lower() in name:
                row = item
                break
        if row and 450 < row.get("y", 0) < 720:
            edit = None
            for item in ui.controls(hwnd):
                if (item.get("name") or "").lower() == "edit draft" and abs(item.get("y", 0) - row["y"]) < 40:
                    edit = item
                    break
            if edit and 450 < edit.get("y", 0) < 760:
                ui.click(edit["x"] + 40, edit["y"] + 30)
                time.sleep(1.6)
                return
        if row and row.get("y", 0) < 450:
            _wheel(2)
        else:
            _wheel(-1)
    raise TimeoutError(f"Could not open {label}")


def _wait_title(hwnd: int) -> dict:
    deadline = time.time() + 180
    while time.time() < deadline:
        try:
            hwnd = s.studio_hwnd() or hwnd
        except RuntimeError:
            time.sleep(0.8)
            continue
        ui.focus(hwnd)
        items = ui.controls(hwnd)
        # Dismiss cancel/leave overlays that block the details form
        names = " ".join((it.get("name") or "").lower() for it in items)
        if "cancel upload" in names:
            for it in items:
                n = (it.get("name") or "").strip().lower()
                if it.get("type") == "Button" and n == "close" and 400 < it.get("y", 0) < 950:
                    s._click_item(it)
                    time.sleep(0.8)
                    break
        box = None
        for item in items:
            if item.get("type") != "Edit":
                continue
            name = (item.get("name") or "").lower()
            y = item.get("y", 0)
            # Real Studio details title — not address bar / filter / TubeBuddy
            if "add a title" in name and "describes your video" in name and 300 < y < 920:
                box = item
                break
            if name.startswith("add a title") and 400 < y < 920 and item.get("w", 0) > 300:
                box = item
                break
        if box:
            return box
        # Already past details (visibility / schedule) — surface a clearer error upstream
        if "schedule as public" in names or ("visibility" in names and "click to expand" in names):
            raise TimeoutError("Title box skipped — upload already on Visibility")
        thanks = ui.find_control(items, "no thanks", type_name="Button")
        if thanks and 0 < thanks.get("y", 0) < 900:
            s._click_item(thanks)
        time.sleep(0.7)
    raise TimeoutError("Title box did not open")


def _clipboard() -> str:
    raw = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
        encoding="utf-8",
        errors="replace",
    )
    return raw or ""


def _copy_field(item: dict, near_top: bool) -> str:
    y = item["y"] + (16 if near_top else max(item["h"] // 2, 1))
    ui.click(item["x"] + 24, y)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    time.sleep(0.05)
    ui.hotkey(ui.VK_CONTROL, 0x43)
    time.sleep(0.25)
    return _clipboard()


def _paste_desc(desc: dict, text: str) -> None:
    ui.click(desc["x"] + 24, desc["y"] + 18)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui._tap(ui.VK_DELETE)
    ui.paste_text(text)


def _type_fields(hwnd: int, clip: dict) -> None:
    title = _wait_title(hwnd)
    ui.fill_control(hwnd, title, clip["title"][:100])
    time.sleep(0.25)

    def _find_desc(items: list[dict]):
        return (
            ui.find_control(items, "tell viewers about your video", type_name="Edit")
            or ui.find_control(items, "tell viewers about your video (type @", type_name="Edit")
            or ui.find_control(items, "tell viewers", type_name="Edit")
        )

    desc = _find_desc(ui.controls(hwnd))
    if not desc:
        # Tab from title into description (more reliable than hunting UIA names)
        ui.click(title["x"] + 40, title["y"] + max(title["h"] // 2, 1))
        time.sleep(0.2)
        ui._tap(0x09)  # VK_TAB
        time.sleep(0.35)
        ui.paste_text(clip["description"][:4900])
        time.sleep(0.4)
        desc = _find_desc(ui.controls(hwnd))
    if not desc:
        # Click roughly under the title box
        ui.click(title["x"] + 40, title["y"] + title["h"] + 80)
        time.sleep(0.3)
        ui.hotkey(ui.VK_CONTROL, ui.VK_A)
        ui._tap(ui.VK_DELETE)
        ui.paste_text(clip["description"][:4900])
        time.sleep(0.35)
        desc = _find_desc(ui.controls(hwnd))
    if not desc:
        # Last resort: scroll details panel
        for _ in range(10):
            _wheel(-2)
            time.sleep(0.25)
            desc = _find_desc(ui.controls(hwnd))
            if desc and 200 < desc.get("y", 0) < 920:
                break
    if desc and 200 < desc.get("y", 0) < 920:
        # Keep the caret inside the description Edit; Ctrl+A elsewhere grabs TubeBuddy chrome.
        for _ in range(2):
            ui.focus(hwnd)
            ui.click(desc["x"] + 30, min(desc["y"] + 24, desc["y"] + max(desc["h"] // 3, 18)))
            time.sleep(0.2)
            ui.hotkey(ui.VK_CONTROL, ui.VK_A)
            time.sleep(0.05)
            ui._tap(ui.VK_DELETE)
            time.sleep(0.05)
            ui.paste_text(clip["description"][:4900])
            time.sleep(0.35)
            desc = _find_desc(ui.controls(hwnd)) or desc
    elif not desc:
        ui.log.warning("Description UIA missing — relied on Tab/click paste")
    # Fill tags if the Add tag box is already on screen.
    tag_box = ui.find_control(ui.controls(hwnd), "add tag", "enter tag", type_name="Edit")
    if tag_box and 200 < tag_box.get("y", 0) < 860:
        ui.fill_control(hwnd, tag_box, ", ".join(clip.get("tags") or []))
        time.sleep(0.15)
        ui._tap(ui.VK_RETURN)
    title = ui.find_control(ui.controls(hwnd), "add a title", type_name="Edit") or title
    got_title = _copy_field(title, False)
    checked = Path(__file__).resolve().parents[1] / "output" / "last_checked.txt"
    checked.write_text(f"TITLE\n{got_title}\n\nDESC_LEN\n{len(clip['description'])}", encoding="utf-8")
    # Clipboard sometimes grabs description too; accept if title prefix is present.
    if clip["title"][:18].lower() not in got_title.lower():
        ui.log.warning("Title check soft-fail: %r", got_title[:80])
        # Re-paste title once more
        title = ui.find_control(ui.controls(hwnd), "add a title", type_name="Edit") or title
        ui.fill_control(hwnd, title, clip["title"][:100])
        time.sleep(0.3)


def _advance(hwnd: int) -> None:
    for _ in range(4):
        nxt = None
        for item in ui.controls(hwnd):
            if item.get("type") == "Button" and (item.get("name") or "").strip().lower() == "next" and 500 < item.get("y", 0) < 900:
                nxt = item
                break
        if not nxt:
            return
        s._click_item(nxt)
        time.sleep(1.0)


def _is_date_btn(item: dict) -> bool:
    name = item.get("name") or ""
    y = item.get("y", 0)
    # Visibility panel date sits lower (~900+) on this Studio layout.
    if item.get("type") != "Button" or not (280 < y < 1100):
        return False
    low = name.lower()
    if "sort" in low or "upload" in low or "premiere" in low:
        return False
    months = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    if any(m in low for m in months) and ("202" in name or "," in name):
        return True
    if name[:3] in {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"}:
        return True
    return False


def _schedule(hwnd: int, when: datetime) -> None:
    import ctypes

    ui.focus(hwnd)
    try:
        ctypes.windll.user32.ShowWindow(hwnd, 3)
        time.sleep(0.35)
        hwnd = s.studio_hwnd()
        ui.focus(hwnd)
    except Exception:
        pass

    # Prefer Visibility tab if present
    for item in ui.controls(hwnd):
        if item.get("type") == "TabItem" and (item.get("name") or "").lower() == "visibility":
            s._click_item(item)
            time.sleep(1.0)
            break

    ui.user32.SetCursorPos(700, 560)
    # Bring Schedule option into view (often starts near y~970)
    for _ in range(10):
        items = ui.controls(hwnd)
        sched_texts = [
            it
            for it in items
            if (it.get("name") or "").strip().lower() == "schedule"
            and it.get("type") == "Text"
            and 180 < it.get("y", 0) < 1050
        ]
        if sched_texts:
            # Prefer the lower "Schedule" visibility option if several exist
            sched_opt = max(sched_texts, key=lambda it: it.get("y", 0))
            if sched_opt.get("y", 0) > 860:
                _wheel(-3)
                time.sleep(0.25)
                continue
            ui.click(
                sched_opt["x"] + 24,
                sched_opt["y"] + max(sched_opt.get("h", 16) // 2, 8),
            )
            time.sleep(1.1)
            break
        _wheel(-3)

    # Expand datetime ("Click to expand" near Save or publish / schedule row)
    date = None
    for _ in range(12):
        expand = None
        date = None
        for item in ui.controls(hwnd):
            name = (item.get("name") or "").lower()
            y = item.get("y", 0)
            if _is_date_btn(item):
                date = item
            if item.get("type") == "Button" and name == "click to expand" and 140 < y < 900:
                expand = item
        if date:
            break
        if expand:
            ui.click(expand["x"] + expand["w"] // 2, expand["y"] + expand["h"] // 2)
            time.sleep(1.1)
            continue
        _wheel(-2)
    if date is None:
        for item in ui.controls(hwnd):
            if _is_date_btn(item):
                date = item
                break
    if date is None:
        raise RuntimeError("Schedule date button was not found")
    s._set_when(hwnd, when)

    def _bottom_schedule():
        hwnd2 = s.studio_hwnd()
        for item in ui.controls(hwnd2):
            name = (item.get("name") or "").strip().lower()
            y = item.get("y", 0)
            x = item.get("x", 0)
            if item.get("type") == "Button" and name == "schedule" and 700 < y < 1050 and x > 900:
                return item
        for item in ui.controls(hwnd2):
            name = (item.get("name") or "").strip().lower()
            if item.get("type") == "Button" and name in {"schedule", "publish"} and 700 < item.get("y", 0) < 1050:
                return item
        return None

    # Wait until processing unlocks the Schedule button (can take several minutes).
    deadline = time.time() + 420
    confirmed = False
    while time.time() < deadline:
        hwnd = s.studio_hwnd()
        ui.focus(hwnd)
        names = " ".join((item.get("name") or "").lower() for item in ui.controls(hwnd))
        if "video scheduled" in names or "got it" in names:
            try:
                s._confirm_scheduled(hwnd)
            except Exception:
                pass
            confirmed = True
            break
        button = _bottom_schedule()
        if not button:
            time.sleep(2.0)
            continue
        # Keep trying — UIA often reports the button while Studio still disables it.
        s._click_item(button)
        time.sleep(1.5)
        try:
            s._confirm_scheduled(hwnd)
            confirmed = True
            break
        except TimeoutError:
            if "disabled while we prepare" in names or "processing will begin" in names:
                ui.log.info("Schedule still locked; waiting for processing…")
                time.sleep(4.0)
                continue
            # One more click attempt after a short wait
            time.sleep(2.0)
    if not confirmed:
        button = _bottom_schedule()
        if not button:
            raise TimeoutError("Schedule button missing after processing wait")
        s._click_item(button)
        try:
            s._confirm_scheduled(hwnd)
        except TimeoutError:
            names = " ".join((item.get("name") or "").lower() for item in ui.controls(hwnd))
            month_names = (
                "january", "february", "march", "april", "may", "june",
                "july", "august", "september", "october", "november", "december",
            )
            if not (any(m in names for m in month_names) and ("pm" in names or "am" in names)):
                raise
            ui.log.warning("No confirmation dialog; publish datetime is on screen, continuing")
    ui.focus(hwnd)
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.8)


def main() -> int:
    ui.setup_log(s.ROOT)
    hwnd = s.studio_hwnd()
    clips = {item["index"]: item for item in s.unique_approved() if item["clip_id"].startswith("F3O5-2fmANE_")}
    for index, label, stamp in JOBS:
        clip = clips[index]
        when = datetime.fromisoformat(stamp).replace(tzinfo=s.PKT)
        ui.log.info("Finishing %s as %s", clip["clip_id"], clip["title"])
        _open_draft(hwnd, label)
        _type_fields(hwnd, clip)
        _advance(hwnd)
        _schedule(hwnd, when)
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        done.add(clip["clip_id"])
        state["scheduled"] = sorted(done)
        slot = when.strftime("%Y-%m-%d %H:%M")
        slots = state.setdefault("used_slots", [])
        if slot not in slots:
            slots.append(slot)
        state["last"] = {"title": clip["title"], "when": slot + " PKT", "clip_id": clip["clip_id"]}
        s.save_state(state)
        ui.log.info("Scheduled %s for %s", clip["title"], slot)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
