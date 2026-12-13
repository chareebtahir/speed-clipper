"""Fill SEO title/desc for Shorts that still need it — scroll rows on-screen first."""
from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _studio_helpers import studio

ROOT = Path(__file__).resolve().parents[1]
SHORTS = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"
user32 = ctypes.windll.user32
VISIBLE = (520, 920)


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def focus() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    user32.ShowWindow(hwnd, 3)
    time.sleep(0.25)
    return studio()


def goto_shorts() -> None:
    focus()
    ui.set_clipboard(SHORTS)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(SHORTS)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.2)
    focus()
    for it in ui.controls(studio()):
        if it.get("type") == "TabItem" and (it.get("name") or "").strip().lower().startswith("shorts"):
            ui.click(it["x"] + 30, it["y"] + 15)
            time.sleep(1.5)
            break


def on_details() -> bool:
    hwnd = studio()
    for h, t, _c in ui._windows():
        if h == hwnd and "video details" in (t or "").lower():
            return True
    return False


def match_clip(title: str):
    title_l = title.lower()
    plain = "".join(ch for ch in title_l if ch.isascii())

    def core(s: str) -> str:
        i = s.find("speed:")
        return s[i:] if i >= 0 else s

    for c in s.unique_approved():
        cp = "".join(ch for ch in c["title"].lower() if ch.isascii())
        if core(cp)[:16] and core(cp)[:16] in core(plain):
            return c
        if c["title"][2:18].lower() in title_l:
            return c
    return None


def all_speed_rows():
    rows = []
    for it in ui.controls(studio()):
        n = it.get("name") or ""
        if it.get("type") != "DataItem" or not n.lower().startswith("select "):
            continue
        title = n[7:]
        if "speed" not in title.lower() and "clip " not in title.lower():
            continue
        rows.append({"y": it.get("y", 0), "title": title, "select": it})
    return rows


def needs_fix(title: str, y: int) -> bool:
    items = ui.controls(studio())
    nearby = " ".join((x.get("name") or "") for x in items if abs(x.get("y", 0) - y) < 50)
    if "add description" in nearby.lower():
        return True
    if "speed" in title.lower() and "#shorts" not in title.lower():
        return True
    if title.lower().startswith("clip "):
        return True
    return False


def scroll_list(notches: int) -> None:
    ui.user32.SetCursorPos(900, 650)
    time.sleep(0.1)
    for _ in range(abs(notches)):
        delta = -360 if notches > 0 else 360  # positive notches => scroll down content
        ui.user32.mouse_event(0x0800, 0, 0, delta, 0)
        time.sleep(0.08)
    time.sleep(0.35)


def bring_title_onscreen(title_key: str) -> dict | None:
    """Scroll until a matching row sits in VISIBLE y band."""
    key = title_key[:28].lower()
    for _ in range(40):
        for r in all_speed_rows():
            if key not in r["title"].lower():
                continue
            y = r["y"]
            if VISIBLE[0] <= y <= VISIBLE[1]:
                return r
            # too high (negative/small) => scroll up (content down) using negative notches count?
            # If y < VISIBLE[0], row is above viewport → scroll up (positive wheel)
            if y < VISIBLE[0]:
                scroll_list(-3)
            else:
                scroll_list(3)
            break
        else:
            # not found in tree — scroll to hunt
            scroll_list(4)
    # final check
    for r in all_speed_rows():
        if key in r["title"].lower() and VISIBLE[0] <= r["y"] <= VISIBLE[1]:
            return r
    return None


def open_details(row: dict) -> bool:
    focus()
    y = row["y"]
    ui.user32.SetCursorPos(900, y + 18)
    time.sleep(0.45)
    for x in (980, 1000, 1020, 960, 1040):
        ui.user32.SetCursorPos(900, y + 18)
        time.sleep(0.2)
        ui.click(x, y + 18)
        for _ in range(14):
            time.sleep(0.3)
            if on_details():
                return True
    return False


def fill_and_save(clip: dict) -> None:
    focus()
    gen = None
    for it in ui.controls(studio()):
        if (it.get("name") or "").strip().lower() == "title generator":
            gen = it
            break
    if gen:
        ui.click(max(gen["x"] - 120, 700), gen["y"] - 45)
    else:
        ui.click(780, 470)
    time.sleep(0.35)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    time.sleep(0.1)
    ui.paste_text(clip["title"][:100])
    time.sleep(0.35)
    ui._tap(0x09)
    time.sleep(0.4)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    time.sleep(0.05)
    ui.paste_text(clip["description"][:4900])
    time.sleep(0.45)
    for it in ui.controls(studio()):
        if it.get("type") == "Button" and (it.get("name") or "").strip().lower() == "save" and it.get("x", 0) > 1500:
            ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
            time.sleep(2.0)
            return
    raise RuntimeError("Save missing")


def main() -> int:
    ui.setup_log(ROOT)
    goto_shorts()
    ok = fail = skip = 0
    # Build worklist from currently known titles needing fix
    targets = []
    seen = set()
    for r in all_speed_rows():
        if not needs_fix(r["title"], r["y"]):
            continue
        k = r["title"][:34]
        if k in seen:
            continue
        seen.add(k)
        targets.append(r["title"])
    log(f"targets={len(targets)}")
    for title in targets:
        log(f"FIX {title[:55]}")
        clip = match_clip(title)
        if not clip:
            skip += 1
            log("SKIP no clip match")
            continue
        try:
            if on_details():
                goto_shorts()
            row = bring_title_onscreen(title)
            if not row:
                raise RuntimeError("could not bring row on screen")
            log(f"onscreen y={row['y']}")
            if not open_details(row):
                raise RuntimeError("details did not open")
            fill_and_save(clip)
            ok += 1
            log(f"OK {clip['title'][:55]}")
            goto_shorts()
        except Exception as exc:
            fail += 1
            log(f"FAIL {title[:40]}: {exc}")
            try:
                goto_shorts()
            except Exception:
                pass
        time.sleep(0.5)
    log(f"COMPLETE ok={ok} fail={fail} skip={skip}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
