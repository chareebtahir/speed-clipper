"""Fill missing descriptions (and upgrade titles) on Public Speed Shorts."""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _type_fields, _wait_title
from post_next import _close_popups
from _studio_helpers import studio

ROOT = Path(__file__).resolve().parents[1]
SHORTS = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"
user32 = ctypes.windll.user32


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def focus() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    user32.ShowWindow(hwnd, 3)
    time.sleep(0.25)
    return studio()


def goto_shorts() -> int:
    hwnd = focus()
    ui.set_clipboard(SHORTS)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(SHORTS)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.0)
    hwnd = focus()
    for it in ui.controls(hwnd):
        if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("shorts"):
            ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
            time.sleep(1.2)
            break
    return focus()


def needs_fix(title: str, nearby_text: str) -> bool:
    low = title.lower()
    near = nearby_text.lower()
    if "add description" in near:
        return True
    # old titles without hashtags / emoji SEO pack
    if "speed" in low and "#shorts" not in low:
        return True
    return False


def match_clip(title: str):
    title_l = title.lower()
    plain = "".join(ch for ch in title_l if ch.isascii())
    best = None
    for c in s.unique_approved():
        ct = c["title"].lower()
        cp = "".join(ch for ch in ct if ch.isascii())
        # strip leading emoji-ish for compare
        core = plain
        for prefix in ("speed:", "ducky:"):
            if prefix in core:
                core = core[core.find(prefix) :]
                break
        cp_core = cp
        for prefix in ("speed:", "ducky:"):
            if prefix in cp_core:
                cp_core = cp_core[cp_core.find(prefix) :]
                break
        if cp_core[:18] and cp_core[:18] in core:
            return c
        if ct[2:18] in title_l:
            best = c
    return best


def rows_needing_fix():
    items = ui.controls(studio())
    selects = []
    for it in items:
        n = it.get("name") or ""
        if it.get("type") != "DataItem" or not n.lower().startswith("select "):
            continue
        y = it.get("y", 0)
        if not (500 < y < 1550):
            continue
        title = n[7:]
        if "speed" not in title.lower() and "#shorts" not in title.lower():
            continue
        nearby = " ".join(
            (x.get("name") or "") for x in items if abs(x.get("y", 0) - y) < 45
        )
        if needs_fix(title, nearby):
            selects.append({"y": y, "title": title, "select": it, "nearby": nearby})
    # unique by title prefix
    seen = set()
    out = []
    for r in selects:
        key = r["title"][:36]
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def open_details(row: dict) -> bool:
    y = row["y"]
    for it in ui.controls(studio()):
        name = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and name in {"details", "edit"} and abs(it.get("y", 0) - y) < 55:
            ui.click(it["x"] + 10, it["y"] + it["h"] // 2)
            time.sleep(2.0)
            return True
    # click title area
    sel = row["select"]
    ui.click(sel["x"] + 200, y + 16)
    time.sleep(2.0)
    return True


def save_and_close() -> None:
    for prefer in ("save", "done"):
        for it in ui.controls(studio()):
            name = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and name == prefer and it.get("x", 0) > 1000:
                ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
                time.sleep(1.4)
                return
    # close X
    for it in ui.controls(studio()):
        name = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and name == "close" and it.get("y", 0) < 300 and it.get("x", 0) > 1400:
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            time.sleep(0.8)
            return
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.5)


def main() -> int:
    ui.setup_log(ROOT)
    goto_shorts()
    ok = fail = skipped = 0
    processed = set()
    empty = 0

    for round_i in range(60):
        focus()
        rows = [r for r in rows_needing_fix() if r["title"][:36] not in processed]
        log(f"round={round_i} need={len(rows)}")
        if not rows:
            empty += 1
            ui.user32.SetCursorPos(900, 700)
            for _ in range(5):
                ui.user32.mouse_event(0x0800, 0, 0, -480, 0)
                time.sleep(0.12)
            time.sleep(0.6)
            if empty >= 2:
                goto_shorts()
            if empty >= 5:
                break
            continue
        empty = 0
        row = rows[0]
        processed.add(row["title"][:36])
        clip = match_clip(row["title"])
        log(f"FIX {row['title'][:55]} | clip={clip['clip_id'] if clip else None}")
        if not clip:
            skipped += 1
            log("SKIP no matching approved clip")
            continue
        try:
            open_details(row)
            _close_popups(studio())
            _wait_title(studio())
            _type_fields(studio(), clip)
            save_and_close()
            ok += 1
            log(f"OK {clip['title'][:50]}")
        except Exception as exc:
            fail += 1
            log(f"FAIL {row['title'][:40]}: {exc}")
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.5)
        if (ok + fail) % 3 == 0:
            goto_shorts()
        time.sleep(0.7)

    log(f"COMPLETE ok={ok} fail={fail} skipped={skipped} tried={len(processed)}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
