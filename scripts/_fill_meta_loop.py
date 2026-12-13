"""Open each Short needing SEO meta via Details pencil (x~980), fill title/desc, Save."""
from __future__ import annotations

import ctypes
import sys
time_mod = __import__("time")
time = time_mod
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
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
    time.sleep(0.2)
    return studio()


def goto_shorts() -> None:
    focus()
    ui.set_clipboard(SHORTS)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(SHORTS)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.0)
    focus()
    for it in ui.controls(studio()):
        if it.get("type") == "TabItem" and (it.get("name") or "").lower().startswith("shorts"):
            ui.click(it["x"] + 20, it["y"] + it["h"] // 2)
            time.sleep(1.2)
            break


def on_details() -> bool:
    for h, t, _c in ui._windows():
        if h == studio() and "video details" in (t or "").lower():
            return True
    return False


def match_clip(title: str):
    title_l = title.lower()
    plain = "".join(ch for ch in title_l if ch.isascii())
    for c in s.unique_approved():
        cp = "".join(ch for ch in c["title"].lower() if ch.isascii())
        # compare from Speed:
        def core(s: str) -> str:
            i = s.find("speed:")
            return s[i:] if i >= 0 else s

        a, b = core(plain), core(cp)
        if b[:16] and b[:16] in a:
            return c
        if c["title"][2:18].lower() in title_l:
            return c
    return None


def rows_need():
    items = ui.controls(studio())
    out = []
    for it in items:
        n = it.get("name") or ""
        if it.get("type") != "DataItem" or not n.lower().startswith("select "):
            continue
        y = it.get("y", 0)
        if not (520 < y < 1500):
            continue
        title = n[7:]
        if "speed" not in title.lower():
            continue
        nearby = " ".join((x.get("name") or "") for x in items if abs(x.get("y", 0) - y) < 45)
        need = ("add description" in nearby.lower()) or ("#shorts" not in title.lower())
        if need:
            out.append({"y": y, "title": title, "select": it})
    seen = set()
    uniq = []
    for r in out:
        k = r["title"][:34]
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    return uniq


def open_details(row: dict) -> bool:
    focus()
    y = row["y"]
    # Prefer title Hyperlink if UIA exposes it near the row
    for it in ui.controls(studio()):
        n = it.get("name") or ""
        if it.get("type") == "Hyperlink" and abs(it.get("y", 0) - y) < 80:
            if row["title"][:18].lower() in n.lower() or n.lower() in row["title"].lower():
                ui.click(it["x"] + 20, it["y"] + 8)
                for _ in range(22):
                    time.sleep(0.3)
                    if on_details():
                        return True
    # Details pencil hover zone (worked at x=980 in probe)
    ui.user32.SetCursorPos(900, y + 18)
    time.sleep(0.5)
    for x in (980, 1000, 1020, 1040, 960):
        ui.user32.SetCursorPos(900, y + 18)
        time.sleep(0.25)
        ui.click(x, y + 18)
        for _ in range(12):
            time.sleep(0.3)
            if on_details():
                return True
    return False


def fill_and_save(clip: dict) -> None:
    focus()
    # Click title field: left of Title Generator button if present, else fixed
    gen = None
    for it in ui.controls(studio()):
        if (it.get("name") or "").strip().lower() == "title generator":
            gen = it
            break
    if gen:
        ui.click(gen["x"] - 80, gen["y"] - 40)
    else:
        ui.click(780, 470)
    time.sleep(0.35)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    time.sleep(0.1)
    ui.paste_text(clip["title"][:100])
    time.sleep(0.35)
    ui._tap(0x09)  # Tab -> description
    time.sleep(0.35)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    time.sleep(0.05)
    ui.paste_text(clip["description"][:4900])
    time.sleep(0.45)
    # Save
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "save" and it.get("x", 0) > 1500:
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            time.sleep(2.0)
            return
    raise RuntimeError("Save missing")


def main() -> int:
    ui.setup_log(ROOT)
    goto_shorts()
    ok = fail = skip = 0
    processed = set()
    empty = 0
    for i in range(50):
        if on_details():
            # go back to list
            goto_shorts()
        rows = [r for r in rows_need() if r["title"][:34] not in processed]
        log(f"round={i} need={len(rows)}")
        if not rows:
            empty += 1
            ui.user32.SetCursorPos(900, 700)
            for _ in range(5):
                ui.user32.mouse_event(0x0800, 0, 0, -480, 0)
                time.sleep(0.1)
            time.sleep(0.5)
            if empty >= 2:
                goto_shorts()
            if empty >= 5:
                break
            continue
        empty = 0
        row = rows[0]
        processed.add(row["title"][:34])
        clip = match_clip(row["title"])
        log(f"FIX {row['title'][:55]} | {clip['clip_id'] if clip else None}")
        if not clip:
            skip += 1
            continue
        try:
            # re-resolve row y fresh (list can shift)
            fresh = None
            for it in ui.controls(studio()):
                n = it.get("name") or ""
                if it.get("type") == "DataItem" and n.lower().startswith("select ") and row["title"][:24].lower() in n.lower():
                    fresh = {"y": it.get("y"), "title": n[7:], "select": it}
                    break
            if fresh:
                row = fresh
            if not open_details(row):
                raise RuntimeError("details did not open")
            fill_and_save(clip)
            ok += 1
            log(f"OK {clip['title'][:55]}")
            goto_shorts()
        except Exception as exc:
            fail += 1
            log(f"FAIL {row['title'][:40]}: {exc}")
            goto_shorts()
        time.sleep(0.6)
    log(f"COMPLETE ok={ok} fail={fail} skip={skip}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
