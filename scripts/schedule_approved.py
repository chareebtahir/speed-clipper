"""Schedule approved Shorts on SPLITPEAK at 1:00, 2:00, 3:00, and 4:00 PM PKT.

Uses the YouTube Studio window already signed in on this laptop.
One video per hour, four per day, starting at the next open slot.
"""
from __future__ import annotations

import ctypes
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ctypes.windll.user32.SetProcessDPIAware()

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import watch_studio_upload as ui  # noqa: E402
from speedclip.package.from_transcript import pack_from_transcript  # noqa: E402

PKT = timezone(timedelta(hours=5))
HOURS = (13, 14, 15, 16)
STATE = ROOT / "output" / "schedule_state.json"


def studio_hwnd() -> int:
    for hwnd, title, _cls in ui._windows():
        if "YouTube Studio" in title and "Google Chrome" in title:
            return hwnd
    for hwnd, title, _cls in ui._windows():
        low = (title or "").lower()
        if "google chrome" in low and (
            "studio.youtube.com" in low
            or "creator studio" in low
            or "channel content" in low
            or "channel customization" in low
        ):
            return hwnd
    raise RuntimeError("YouTube Studio Chrome window not found")


def unique_approved() -> list[dict]:
    rows = []
    root = ROOT / "output" / "approved"
    for meta_path in root.glob("*/*/meta.json"):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if meta.get("status") == "rejected":
            continue
        video = ui.clip_video(meta_path, meta)
        if not video or video.stat().st_size < 800_000:
            continue
        clip_id = str(meta.get("clip_id") or meta_path.parent.name)
        parts = clip_id.split("_")
        index = parts[-2] if len(parts) >= 3 and parts[-2].isdigit() else "00"
        key = (str(meta.get("channel_id") or ""), str(meta.get("video_id") or ""), index)
        rows.append((meta_path.stat().st_mtime, key, meta_path, video, meta, index))
    best: dict[tuple, tuple] = {}
    for row in rows:
        key = row[1]
        if key not in best or row[0] > best[key][0]:
            best[key] = row
    ordered = sorted(best.values(), key=lambda row: (row[1][0] != "duckybhai", row[1][1], int(row[5])))
    clips = []
    used_titles: dict[str, int] = {}
    for _mtime, key, meta_path, video, meta, index in ordered:
        pack = pack_from_transcript(meta, used_titles)
        clips.append({
            "clip_id": str(meta.get("clip_id") or meta_path.parent.name),
            "meta": str(meta_path),
            "video": str(video),
            "title": pack["title"],
            "description": pack["description"],
            "tags": pack["tags"],
            "channel": key[0],
            "index": index,
        })
    return clips


def next_slots(count: int, used: list[str]) -> list[datetime]:
    """Return the next free 1–4 PM PKT slots.

    Horizon scales with demand: 4 slots/day, so ~count/4 days, with a
    floor so short batches still work after a long used_slots backlog.
    """
    taken = set(used)
    start_day = datetime.now(PKT).date()
    # 4 posts/day → need ceil(count/4) free days beyond already-taken ones.
    horizon_days = max(120, (count + 3) // 4 + 30, len(taken) // 4 + 90)
    slots = []
    for day_offset in range(0, horizon_days):
        day = start_day + timedelta(days=day_offset)
        for hour in HOURS:
            slot = datetime(day.year, day.month, day.day, hour, 0, tzinfo=PKT)
            if slot <= datetime.now(PKT) + timedelta(minutes=20):
                continue
            stamp = slot.strftime("%Y-%m-%d %H:%M")
            if stamp in taken:
                continue
            slots.append(slot)
            if len(slots) >= count:
                return slots
    return slots


def load_state() -> dict:
    if STATE.exists():
        raw = STATE.read_text(encoding="utf-8")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Concurrent writes sometimes append a second object — keep the first.
            obj, _idx = json.JSONDecoder().raw_decode(raw)
            STATE.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
            return obj
    return {"scheduled": [], "used_slots": []}


def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE)


def ensure_picker(hwnd: int) -> int:
    hwnd = studio_hwnd()
    ui.focus(hwnd)
    thanks = ui.find_control(ui.controls(hwnd), "no thanks", type_name="Button")
    if thanks and 0 < thanks.get("y", 0) < 900:
        _click_item(thanks)
        time.sleep(0.4)
    if ui.find_control(ui.controls(hwnd), "select files", type_name="Button"):
        return hwnd
    ui.open_url(ui.UPLOAD_URL)
    deadline = time.time() + 45
    while time.time() < deadline:
        hwnd = studio_hwnd()
        ui.focus(hwnd)
        if "appeal" in ui._text(hwnd).lower():
            raise RuntimeError("YouTube Studio is on the channel appeal page, so uploads are blocked.")
        if ui.find_control(ui.controls(hwnd), "select files", type_name="Button"):
            return hwnd
        time.sleep(1.5)
    raise TimeoutError("Upload dialog did not open")


def _wheel(hwnd: int, notches: int) -> None:
    ui.user32.mouse_event.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_int, ctypes.c_size_t]
    ui.focus(hwnd)
    ui.user32.SetCursorPos(1000, 520)
    ui.user32.mouse_event(0x0800, 0, 0, 120 * notches, 0)
    time.sleep(0.25)


def _onscreen(hwnd: int, predicate, low: int = 180, high: int = 880):
    item = None
    for _ in range(14):
        items = ui.controls(hwnd)
        item = predicate(items)
        if item and low < item["y"] < high:
            return item
        if item and item["y"] >= high:
            _wheel(hwnd, -1)
        else:
            _wheel(hwnd, 1)
    raise TimeoutError("Could not scroll the control into view")


def _dump(hwnd: int, name: str) -> None:
    items = ui.controls(hwnd)
    lines = [
        f"{item.get('type')} | {item.get('y')} | {item.get('name')}"
        for item in items
    ]
    path = ROOT / "output" / name
    path.write_text("\n".join(lines), encoding="utf-8")


def _click_item(item: dict) -> None:
    ui.click(item["x"] + min(24, max(item["w"] // 2, 1)), item["y"] + item["h"] // 2)


def _title_box(items: list[dict]) -> dict | None:
    box = ui.find_control(items, "add a title", type_name="Edit")
    if box:
        return box
    edits = [item for item in items if item.get("type") == "Edit" and 180 < item.get("y", 0) < 760]
    edits.sort(key=lambda item: item["y"])
    return edits[0] if edits else None


def _fill_tags(hwnd: int, tags: list[str]) -> None:
    items = ui.controls(hwnd)
    tags_open = ui.find_control(items, "add tag", "enter tag", type_name="Edit") or ui.find_control(
        items, "tags", type_name="Text"
    )
    if not tags_open:
        show = _onscreen(hwnd, lambda found: ui.find_control(found, "show more"), low=120, high=820)
        _click_item(show)
        time.sleep(0.6)
    text = ", ".join(tags)

    def _tag_edit(found):
        return ui.find_control(found, "add tag", "enter tag", type_name="Edit")

    try:
        box = _onscreen(hwnd, _tag_edit, low=120, high=840)
        ui.fill_control(hwnd, box, text)
    except TimeoutError:
        label = _onscreen(
            hwnd,
            lambda found: ui.find_control(found, "tags", type_name="Text"),
            low=120,
            high=800,
        )
        ui.focus(hwnd)
        ui.click(label["x"] + 80, label["y"] + label["h"] + 28)
        time.sleep(0.15)
        ui.hotkey(ui.VK_CONTROL, ui.VK_A)
        ui.paste_text(text)
    time.sleep(0.15)
    ui._tap(ui.VK_RETURN)


def _fill_details(hwnd: int, clip: dict) -> None:
    title_box = _onscreen(hwnd, _title_box)
    ui.fill_control(hwnd, title_box, clip["title"][:100])
    time.sleep(0.2)
    desc = _onscreen(
        hwnd,
        lambda items: ui.find_control(items, "tell viewers about your video", type_name="Edit"),
        high=840,
    )
    ui.fill_control(hwnd, desc, clip["description"][:4900])
    _fill_tags(hwnd, clip["tags"])
    kids = _onscreen(
        hwnd,
        lambda items: ui.find_control(items, "no, it's not made for kids", type_name="RadioButton"),
    )
    ui.click(kids["x"] + 24, kids["y"] + kids["h"] // 2)
    time.sleep(0.4)


def _select_row(hwnd: int, clip: dict) -> None:
    filename = Path(clip["video"]).name.lower()
    stem = Path(clip["video"]).stem.lower()
    title = clip["title"].lower()
    for _ in range(8):
        items = ui.controls(hwnd)
        for needle in (filename, stem, title[:40]):
            item = ui.find_control(items, needle)
            if item and 40 < item.get("y", 0) < 860:
                _click_item(item)
                time.sleep(0.7)
                return
        time.sleep(0.4)
    raise TimeoutError(f"Could not select {clip['clip_id']} in the upload list")


def _confirm_scheduled(hwnd: int) -> None:
    deadline = time.time() + 50
    while time.time() < deadline:
        items = ui.controls(hwnd)
        got = ui.find_control(items, "got it", type_name="Button")
        if got and 80 < got.get("y", 0) < 900:
            _click_item(got)
            time.sleep(0.6)
            continue
        names = " | ".join((item.get("name") or "") for item in items).lower()
        if "video scheduled" in names or "videos scheduled" in names or "will be set to public" in names:
            return
        # Studio often leaves the publish datetime on the visibility page after Schedule.
        months = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
        if any(m in names for m in months) and (" pm" in names or " am" in names or " pm" in names or " am" in names):
            if not ui.find_control(items, "got it", type_name="Button"):
                return
        time.sleep(1.0)
    items = ui.controls(hwnd)
    names = " | ".join((item.get("name") or "") for item in items).lower()
    months = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
    if any(m in names for m in months) and ("pm" in names or "am" in names):
        return
    _dump(hwnd, "schedule_miss.txt")
    raise TimeoutError("Schedule confirmation did not appear")


def schedule_batch(clips: list[dict], slots: list[datetime]) -> None:
    """Upload up to five Shorts in one Studio dialog, each with its own copy and time."""
    if len(clips) != len(slots) or not clips:
        raise ValueError("Each clip needs its own schedule slot")
    hwnd = ensure_picker(0)
    ui.log.info("Uploading %d shorts, first title %s", len(clips), clips[0]["title"])
    ui.click_control(hwnd, "select files", type_name="Button", timeout=20)
    ui.choose_files([Path(clip["video"]) for clip in clips])
    _onscreen(hwnd, lambda items: ui.find_control(items, "add a title", type_name="Edit"))
    _dump(hwnd, "batch_details.txt")
    for index, clip in enumerate(clips):
        if index:
            _select_row(hwnd, clip)
        ui.log.info("Details for %s: %s", clip["clip_id"], clip["title"])
        _fill_details(hwnd, clip)
    for _ in range(3):
        nxt = _onscreen(hwnd, lambda items: ui.find_control(items, "next", type_name="Button"), low=100, high=900)
        _click_item(nxt)
        time.sleep(1.4)
    for clip, when in zip(clips, slots):
        if len(clips) > 1:
            _select_row(hwnd, clip)
        expand = _onscreen(hwnd, lambda items: ui.find_control(items, "click to expand", type_name="Button"))
        _click_item(expand)
        time.sleep(0.6)
        _set_when(hwnd, when)
    ui.click_control(hwnd, "schedule", type_name="Button", timeout=20)
    _confirm_scheduled(hwnd)
    ui.focus(hwnd)
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.8)


def schedule_one(clip: dict, when: datetime) -> None:
    schedule_batch([clip], [when])


def _set_when(hwnd: int, when: datetime) -> None:
    """Studio timezone on this channel is GMT+0500, so 1–4 PM is Pakistan time."""
    date_text = when.strftime("%b %d, %Y").replace(" 0", " ")
    time_text = when.strftime("%I:%M %p").lstrip("0")
    items = ui.controls(hwnd)
    months = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"}
    date_btn = None
    for item in items:
        name = item.get("name") or ""
        low = name.lower()
        if item.get("type") != "Button" or "sort" in low:
            continue
        if date_text.split(",")[-1].strip() in name and name[:3] in months:
            date_btn = item
            break
        if any(m in low for m in ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")) and "202" in name:
            date_btn = item
            break
    if date_btn is None:
        date_btn = ui.find_control(items, "202", type_name="Button")
    if date_btn is None:
        raise RuntimeError("Schedule date button was not found")
    if date_text not in (date_btn.get("name") or ""):
        ui.click(date_btn["x"] + 40, date_btn["y"] + date_btn["h"] // 2)
        time.sleep(0.2)
        ui.hotkey(ui.VK_CONTROL, ui.VK_A)
        ui.paste_text(date_text)
        ui._tap(ui.VK_RETURN)
        time.sleep(0.4)
        items = ui.controls(hwnd)
        for item in items:
            name = item.get("name") or ""
            if item.get("type") == "Button" and name[:3] in {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"}:
                date_btn = item
                break
    # Time box sits just to the right of the date button.
    ui.click(date_btn["x"] + date_btn["w"] + 50, date_btn["y"] + date_btn["h"] // 2)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(time_text)
    ui._tap(ui.VK_RETURN)
    time.sleep(0.3)


def main() -> int:
    limit = 0
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    ui.setup_log(ROOT)
    state = load_state()
    done = set(state.get("scheduled") or [])
    clips = [c for c in unique_approved() if c["clip_id"] not in done]
    slots = next_slots(len(clips), state.get("used_slots") or [])
    ui.log.info("%d clips left to schedule. Next slot %s", len(clips), slots[0].isoformat() if slots else "none")
    if limit:
        clips = clips[:limit]
        slots = slots[:limit]
    batch_size = 5
    for start in range(0, len(clips), batch_size):
        batch = clips[start:start + batch_size]
        batch_slots = slots[start:start + batch_size]
        try:
            schedule_batch(batch, batch_slots)
        except Exception as exc:
            ui.log.exception("Failed batch starting %s: %s", batch[0]["clip_id"], exc)
            state.setdefault("failures", {})[batch[0]["clip_id"]] = str(exc)[:500]
            save_state(state)
            return 1
        for clip, slot in zip(batch, batch_slots):
            done.add(clip["clip_id"])
            state.setdefault("used_slots", []).append(slot.strftime("%Y-%m-%d %H:%M"))
            state["last"] = {
                "title": clip["title"],
                "when": slot.strftime("%Y-%m-%d %H:%M PKT"),
                "clip_id": clip["clip_id"],
            }
        state["scheduled"] = sorted(done)
        save_state(state)
        ui.log.info("Scheduled %d shorts through %s", len(batch), batch[-1]["title"])
        time.sleep(2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
