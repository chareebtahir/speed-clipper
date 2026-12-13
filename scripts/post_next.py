"""Upload the next five approved Shorts, then give each its own title and time."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _open_draft, _schedule, _type_fields

BATCH = 5


def _close_popups(hwnd: int) -> None:
    for _ in range(3):
        clicked = False
        for item in ui.controls(hwnd):
            name = (item.get("name") or "").strip().lower()
            if item.get("type") != "Button" or item.get("y", 0) < 250:
                continue
            if name in {"close", "no thanks"} and item.get("w", 0) < 180:
                ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
                time.sleep(0.5)
                clicked = True
                break
            if name == "save and close":
                ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
                time.sleep(0.8)
                clicked = True
                break
        if not clicked:
            return


def _wait_uploaded(hwnd: int, clips: list[dict]) -> None:
    stems = [Path(clip["video"]).stem.lower() for clip in clips]
    deadline = time.time() + 900
    while time.time() < deadline:
        names = [(item.get("name") or "").lower() for item in ui.controls(hwnd)]
        blob = " | ".join(names)
        if "uploads complete" in blob:
            return
        ready = sum(1 for stem in stems if any(stem in name and "100%" in name for name in names))
        header = next((name for name in names if name.startswith("upload")), "")
        ui.log.info("%s | ready %d/%d", header or "tray", ready, len(stems))
        if ready >= len(stems):
            return
        time.sleep(5)
    raise TimeoutError("The five files did not finish uploading")


SHORTS_URL = (
    "https://studio.youtube.com/channel/UChCQlZueYWjrFKhm4Oetqdw/videos/short"
    '?d=ud&filter=%5B%5D&sort=%7B%22columnType%22%3A%22date%22%2C%22sortOrder%22%3A%22DESCENDING%22%7D'
)


def _goto_shorts(hwnd: int) -> int:
    ui.open_url(SHORTS_URL)
    deadline = time.time() + 25
    while time.time() < deadline:
        hwnd = s.studio_hwnd() or hwnd
        ui.focus(hwnd)
        items = ui.controls(hwnd)
        if ui.find_control(items, "shorts", type_name="TabItem") or ui.find_control(items, "filter", type_name="Edit"):
            return hwnd
        time.sleep(1)
    return s.studio_hwnd() or hwnd


def _expand_tray(hwnd: int) -> None:
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").lower()
        if item.get("type") != "Button" or item.get("y", 0) < 400 or item.get("y", 0) > 750:
            continue
        if name.startswith("uploads complete") or name.startswith("uploading"):
            # click left side of the bar so we don't hit the X
            ui.click(item["x"] + min(60, item["w"] // 4), item["y"] + item["h"] // 2)
            time.sleep(0.7)
            return


def _edit_from_tray(hwnd: int, clip: dict) -> None:
    stem = Path(clip["video"]).stem.lower()
    needle = f"edit video {stem}"
    deadline = time.time() + 40
    while time.time() < deadline:
        _expand_tray(hwnd)
        for item in ui.controls(hwnd):
            name = (item.get("name") or "").lower()
            if item.get("type") == "Button" and needle in name and 400 < item.get("y", 0) < 900:
                ui.click(item["x"] + 40, item["y"] + item["h"] // 2)
                time.sleep(2.0)
                return
        time.sleep(1)
    raise TimeoutError(f"Tray edit missing for {stem}")


def _post_batch(clips: list[dict]) -> None:
    state = s.load_state()
    slots = s.next_slots(len(clips), state.get("used_slots") or [])
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    _close_popups(hwnd)
    hwnd = s.ensure_picker(hwnd)
    ui.click_control(hwnd, "select files", type_name="Button", timeout=20)
    ui.choose_files([Path(clip["video"]) for clip in clips])
    ui.log.info("Uploading %s", ", ".join(clip["clip_id"] for clip in clips))
    _wait_uploaded(hwnd, clips)
    time.sleep(1)
    done = set(state.get("scheduled") or [])
    for clip, when in zip(clips, slots):
        ui.log.info("Finishing %s as %s at %s", clip["clip_id"], clip["title"], when.strftime("%Y-%m-%d %H:%M"))
        hwnd = s.studio_hwnd() or hwnd
        _edit_from_tray(hwnd, clip)
        _type_fields(hwnd, clip)
        _advance(hwnd)
        _schedule(hwnd, when)
        _close_popups(hwnd)
        done.add(clip["clip_id"])
        state["scheduled"] = sorted(done)
        stamp = when.strftime("%Y-%m-%d %H:%M")
        if stamp not in state.setdefault("used_slots", []):
            state["used_slots"].append(stamp)
        state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
        s.save_state(state)
        ui.log.info("Scheduled %s for %s", clip["title"], stamp)


def main() -> int:
    ui.setup_log(s.ROOT)
    while True:
        state = s.load_state()
        done = set(state.get("scheduled") or [])
        clips = [clip for clip in s.unique_approved() if clip["clip_id"] not in done][:BATCH]
        if not clips:
            ui.log.info("Nothing left to post")
            return 0
        _post_batch(clips)


if __name__ == "__main__":
    raise SystemExit(main())
