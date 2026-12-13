"""Open private/draft Speed Shorts in Studio content and schedule them 1–4 PM PKT."""
from __future__ import annotations

import ctypes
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
CONTENT = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/upload"
user32 = ctypes.windll.user32


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def maximize(hwnd: int) -> int:
    ui.focus(hwnd)
    user32.ShowWindow(hwnd, 3)
    time.sleep(0.5)
    return studio()


def goto_content(hwnd: int) -> int:
    ui.focus(hwnd)
    ui.set_clipboard(CONTENT)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.2)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(CONTENT)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.5)
    return maximize(studio())


def remaining_clips() -> list[dict]:
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    return [c for c in s.unique_approved() if c["clip_id"] not in done]


def find_draft_rows(hwnd: int) -> list[dict]:
    rows = []
    for item in ui.controls(hwnd):
        name = item.get("name") or ""
        low = name.lower()
        if item.get("type") != "DataItem":
            continue
        if not name.lower().startswith("select "):
            continue
        if "speed:" not in low and "#shorts" not in low and "splitpeak" not in low:
            continue
        # Prefer emoji / hashtag drafts
        rows.append(item)
    return rows


def click_edit_draft(hwnd: int, row: dict) -> bool:
    # Try Edit draft button near the row
    y = row.get("y", 0)
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "Button" and name in {"edit draft", "edit"} and abs(item.get("y", 0) - y) < 80:
            ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
            time.sleep(2.0)
            return True
    # Fallback: double-click the row title area
    ui.click(row["x"] + 120, row["y"] + max(row.get("h", 40) // 2, 10))
    time.sleep(0.3)
    ui.click(row["x"] + 120, row["y"] + max(row.get("h", 40) // 2, 10))
    time.sleep(2.0)
    return True


def advance_visibility(hwnd: int) -> int:
    for _ in range(12):
        hwnd = studio()
        items = ui.controls(hwnd)
        radios = {
            (it.get("name") or "").strip().lower()
            for it in items
            if it.get("type") == "RadioButton" and 250 < it.get("y", 0) < 1100
        }
        if radios & {"public", "private", "unlisted"}:
            return hwnd
        nxt = None
        for item in items:
            name = (item.get("name") or "").strip().lower()
            if item.get("type") == "Button" and name == "next" and item.get("x", 0) > 900 and 500 < item.get("y", 0) < 980:
                nxt = item
                break
        if not nxt:
            raise TimeoutError("Next missing before Visibility")
        s._click_item(nxt)
        time.sleep(1.5)
    raise TimeoutError("Never reached Visibility")


def mark_ok(clip: dict, when) -> None:
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    done.add(clip["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    if stamp not in state.setdefault("used_slots", []):
        state["used_slots"].append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
    state["skipped"] = [x for x in (state.get("skipped") or []) if x != clip["clip_id"]]
    state.get("failures", {}).pop(clip["clip_id"], None)
    s.save_state(state)


def match_clip(row_name: str, clips: list[dict]):
    low = row_name.lower()
    for c in clips:
        key = c["title"][:28].lower()
        # strip emoji for match
        key_plain = "".join(ch for ch in key if ch.isascii())
        row_plain = "".join(ch for ch in low if ch.isascii())
        if key_plain[:20] and key_plain[:20] in row_plain:
            return c
        if c["title"][2:22].lower() in low:  # skip leading emoji
            return c
    return None


def main() -> int:
    ui.setup_log(ROOT)
    hwnd = maximize(studio())
    hwnd = goto_content(hwnd)
    _close_popups(hwnd)
    ok = fail = 0

    # Switch to Shorts tab if present
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "TabItem" and name == "shorts" and 250 < item.get("y", 0) < 520:
            s._click_item(item)
            time.sleep(1.5)
            break

    while True:
        clips = remaining_clips()
        if not clips:
            log(f"COMPLETE ok={ok} fail={fail}")
            return 0 if fail == 0 else 1

        hwnd = studio()
        rows = find_draft_rows(hwnd)
        log(f"draft_rows={len(rows)} remaining_clips={len(clips)}")
        if not rows:
            # Nothing left to schedule from drafts
            log("No Speed draft rows found on content page")
            for c in clips:
                log(f"STILL_NEED_UPLOAD {c['clip_id']} {c['title'][:50]}")
            return 1 if clips else 0

        row = rows[0]
        clip = match_clip(row.get("name") or "", clips)
        when = s.next_slots(1, s.load_state().get("used_slots") or [])[0]
        log(f"OPEN {(row.get('name') or '')[:70]}")
        log(f"MATCH {clip['clip_id'] if clip else None} @ {when.strftime('%Y-%m-%d %H:%M')}")

        try:
            click_edit_draft(hwnd, row)
            hwnd = studio()
            # Refresh title/desc if we matched a clip
            if clip:
                try:
                    _wait_title(hwnd)
                    _type_fields(hwnd, clip)
                except Exception as exc:
                    log(f"title refresh soft: {exc}")
            hwnd = advance_visibility(hwnd)
            _schedule(hwnd, when)
            _close_popups(hwnd)
            if clip:
                mark_ok(clip, when)
                ok += 1
                log(f"OK {clip['title'][:50]} @ {when.strftime('%Y-%m-%d %H:%M')} PKT")
            else:
                log("OK draft scheduled (unmatched clip id)")
                ok += 1
        except Exception as exc:
            fail += 1
            log(f"FAIL: {exc}")
            try:
                ui.focus(studio())
                ui._tap(ui.VK_ESCAPE)
                time.sleep(0.5)
                dismiss_leave_site()
            except Exception:
                pass
            hwnd = goto_content(studio())
            time.sleep(1.0)
            if fail >= 6:
                return 1
        time.sleep(1.2)
        hwnd = goto_content(studio())


if __name__ == "__main__":
    raise SystemExit(main())
