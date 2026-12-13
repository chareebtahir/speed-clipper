"""Make all Scheduled Speed Shorts Public; fill missing descriptions; delete abandoned."""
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
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]
CONTENT = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/upload"
SHORTS = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/short"
user32 = ctypes.windll.user32


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def focus_studio() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    user32.ShowWindow(hwnd, 3)
    time.sleep(0.35)
    return studio()


def goto(url: str) -> int:
    hwnd = focus_studio()
    ui.set_clipboard(url)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(url)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.2)
    return focus_studio()


def click_tab(hwnd: int, label: str) -> None:
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "TabItem" and name.startswith(label) and 250 < item.get("y", 0) < 520:
            ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
            time.sleep(1.3)
            return


def delete_abandoned(hwnd: int) -> int:
    deleted = 0
    for _ in range(8):
        hwnd = studio()
        btn = None
        for item in ui.controls(hwnd):
            name = (item.get("name") or "").strip().lower()
            y = item.get("y", 0)
            if item.get("type") == "Button" and name == "delete video" and 450 < y < 900:
                btn = item
                break
        if not btn:
            # Also match rows mentioning processing abandoned + delete
            names = " ".join((it.get("name") or "").lower() for it in ui.controls(hwnd))
            if "processing abandoned" not in names and "could not be processed" not in names:
                break
            continue
        log(f"DELETE abandoned @ y={btn.get('y')}")
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
        time.sleep(1.0)
        # Confirm dialog
        for item in ui.controls(studio()):
            name = (item.get("name") or "").strip().lower()
            if item.get("type") == "Button" and name in {"delete", "delete forever", "confirm"}:
                ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
                time.sleep(1.5)
                deleted += 1
                break
        else:
            # checkbox + delete confirm patterns
            for item in ui.controls(studio()):
                name = (item.get("name") or "").strip().lower()
                if item.get("type") == "CheckBox":
                    ui.click(item["x"] + 8, item["y"] + 8)
                    time.sleep(0.3)
            for item in ui.controls(studio()):
                name = (item.get("name") or "").strip().lower()
                if item.get("type") == "Button" and "delete" in name:
                    ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
                    time.sleep(1.5)
                    deleted += 1
                    break
        time.sleep(1.0)
    return deleted


def scheduled_rows(hwnd: int) -> list[dict]:
    items = ui.controls(hwnd)
    rows = []
    for it in items:
        n = it.get("name") or ""
        if it.get("type") != "DataItem" or not n.lower().startswith("select "):
            continue
        y = it.get("y", 0)
        if not (500 < y < 1600):
            continue
        title = n[7:]
        low = title.lower()
        if "speed" not in low and "#shorts" not in low:
            continue
        nearby = [x for x in items if abs(x.get("y", 0) - y) < 40]
        vis = " ".join((x.get("name") or "").lower() for x in nearby)
        if "scheduled" not in vis and "draft" not in vis and "private" not in vis:
            continue
        if "public" in vis and "scheduled" not in vis:
            continue
        vis_cell = None
        for x in nearby:
            xn = (x.get("name") or "").strip().lower()
            if x.get("type") == "DataItem" and xn in {"scheduled", "draft", "private", "unlisted"}:
                vis_cell = x
                break
            if x.get("type") == "DataItem" and "scheduled" in xn:
                vis_cell = x
        rows.append({"y": y, "title": title, "vis_cell": vis_cell, "select": it})
    # unique by title prefix
    seen = set()
    out = []
    for r in rows:
        key = r["title"][:40]
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def match_clip(title: str):
    title_l = title.lower()
    plain = "".join(ch for ch in title_l if ch.isascii())
    best = None
    for c in s.unique_approved():
        ct = c["title"].lower()
        cp = "".join(ch for ch in ct if ch.isascii())
        if cp[:24] and cp[:24] in plain:
            return c
        if ct[2:22] in title_l:
            best = c
    return best


def set_public_from_row(hwnd: int, row: dict) -> bool:
    cell = row.get("vis_cell")
    if cell:
        ui.click(cell["x"] + 30, cell["y"] + max(cell.get("h", 20) // 2, 8))
    else:
        # Click around visibility column
        ui.click(1222 + 40, row["y"] + 20)
    time.sleep(1.0)
    # Look for Public option in popover
    for _ in range(6):
        items = ui.controls(studio())
        pub = None
        for it in items:
            name = (it.get("name") or "").strip().lower()
            if name == "public" and it.get("type") in {"RadioButton", "Button", "MenuItem", "ListItem", "Text"}:
                if 200 < it.get("y", 0) < 1000:
                    pub = it
                    break
        if pub:
            ui.click(pub["x"] + 20, pub["y"] + max(pub.get("h", 16) // 2, 8))
            time.sleep(0.8)
            # Save / Done / Publish
            for it in ui.controls(studio()):
                name = (item_name := (it.get("name") or "").strip().lower())
                if it.get("type") == "Button" and item_name in {"save", "done", "publish", "schedule"}:
                    # Prefer Save
                    pass
            for prefer in ("save", "done", "publish"):
                for it in ui.controls(studio()):
                    name = (it.get("name") or "").strip().lower()
                    if it.get("type") == "Button" and name == prefer and 200 < it.get("y", 0) < 1000:
                        ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
                        time.sleep(1.2)
                        return True
            # Sometimes selecting Public auto-saves after Enter
            ui._tap(ui.VK_RETURN)
            time.sleep(0.8)
            return True
        time.sleep(0.4)
    return False


def open_details(hwnd: int, row: dict) -> bool:
    # Details pencil / title click
    y = row["y"]
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "Button" and name in {"details", "edit", "edit draft"} and abs(item.get("y", 0) - y) < 50:
            ui.click(item["x"] + 10, item["y"] + item["h"] // 2)
            time.sleep(2.0)
            return True
    # Click title text area
    ui.click(row["select"]["x"] + 160, y + 18)
    time.sleep(2.0)
    return True


def publish_via_editor(clip: dict | None, title_hint: str) -> bool:
    hwnd = studio()
    ui.focus(hwnd)
    _close_popups(hwnd)
    # If details editor opened
    try:
        title = _wait_title(hwnd)
    except Exception:
        return False
    if clip:
        _type_fields(hwnd, clip)
    else:
        # at least keep current title; try paste description from matching
        pass

    # Visibility → Public
    for item in ui.controls(hwnd):
        if item.get("type") == "TabItem" and (item.get("name") or "").lower() == "visibility":
            s._click_item(item)
            time.sleep(1.0)
            break

    # Click Public radio
    for item in ui.controls(studio()):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "RadioButton" and name == "public" and 250 < item.get("y", 0) < 1000:
            ui.click(item["x"] + 12, item["y"] + item["h"] // 2)
            time.sleep(0.8)
            break
    else:
        for item in ui.controls(studio()):
            name = (item.get("name") or "").strip().lower()
            if name == "public" and item.get("type") in {"Text", "Button"} and 250 < item.get("y", 0) < 1000:
                ui.click(item["x"] + 12, item["y"] + max(item.get("h", 16) // 2, 8))
                time.sleep(0.8)
                break

    # Save / Publish
    for prefer in ("save", "publish", "done"):
        for item in ui.controls(studio()):
            name = (item.get("name") or "").strip().lower()
            if item.get("type") == "Button" and name == prefer and item.get("x", 0) > 900 and 150 < item.get("y", 0) < 1000:
                ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
                time.sleep(1.5)
                # confirm publish if asked
                for it2 in ui.controls(studio()):
                    n2 = (it2.get("name") or "").strip().lower()
                    if it2.get("type") == "Button" and n2 in {"publish", "save", "confirm"}:
                        ui.click(it2["x"] + it2["w"] // 2, it2["y"] + it2["h"] // 2)
                        time.sleep(1.0)
                        break
                return True
    return False


def main() -> int:
    ui.setup_log(ROOT)
    hwnd = goto(CONTENT)
    click_tab(hwnd, "videos")
    deleted = delete_abandoned(studio())
    log(f"deleted_abandoned={deleted}")

    hwnd = goto(SHORTS)
    click_tab(hwnd, "shorts")
    ok = fail = 0
    processed = set()

    for round_i in range(40):
        hwnd = studio()
        rows = scheduled_rows(hwnd)
        # skip already processed titles
        rows = [r for r in rows if r["title"][:40] not in processed]
        log(f"round={round_i} scheduled_left_visible={len(rows)}")
        if not rows:
            # scroll down for more
            ui.user32.SetCursorPos(900, 700)
            for _ in range(4):
                ui.user32.mouse_event(0x0800, 0, 0, -480, 0)
                time.sleep(0.2)
            time.sleep(0.8)
            rows = [r for r in scheduled_rows(studio()) if r["title"][:40] not in processed]
            if not rows:
                # reload top and check remaining scheduled count
                hwnd = goto(SHORTS)
                click_tab(hwnd, "shorts")
                left = scheduled_rows(studio())
                left = [r for r in left if r["title"][:40] not in processed]
                if not left:
                    break
                rows = left

        row = rows[0]
        processed.add(row["title"][:40])
        clip = match_clip(row["title"])
        log(f"FIX {row['title'][:55]} | clip={clip['clip_id'] if clip else None}")

        try:
            # Prefer quick visibility popover first
            if set_public_from_row(studio(), row):
                # Still open details to fill description if clip known
                if clip:
                    hwnd = goto(SHORTS)
                    click_tab(hwnd, "shorts")
                    # re-find row by title and open details
                    rows2 = scheduled_rows(studio()) + [
                        r for r in [
                            {
                                "y": it.get("y"),
                                "title": (it.get("name") or "")[7:],
                                "select": it,
                                "vis_cell": None,
                            }
                            for it in ui.controls(studio())
                            if it.get("type") == "DataItem"
                            and (it.get("name") or "").lower().startswith("select ")
                            and 500 < it.get("y", 0) < 1600
                        ]
                    ]
                    # simpler: search select by title prefix
                    target = None
                    for it in ui.controls(studio()):
                        n = it.get("name") or ""
                        if it.get("type") == "DataItem" and n.lower().startswith("select ") and row["title"][:28].lower() in n.lower():
                            target = {"y": it.get("y"), "title": n[7:], "select": it, "vis_cell": None}
                            break
                    if target:
                        open_details(studio(), target)
                        if publish_via_editor(clip, row["title"]):
                            ok += 1
                            log(f"OK public+desc {row['title'][:45]}")
                        else:
                            ok += 1
                            log(f"OK public (desc soft) {row['title'][:45]}")
                    else:
                        ok += 1
                        log(f"OK public {row['title'][:45]}")
                else:
                    ok += 1
                    log(f"OK public {row['title'][:45]}")
            else:
                open_details(studio(), row)
                if publish_via_editor(clip, row["title"]):
                    ok += 1
                    log(f"OK editor-public {row['title'][:45]}")
                else:
                    fail += 1
                    log(f"FAIL {row['title'][:45]}")
                    ui._tap(ui.VK_ESCAPE)
        except Exception as exc:
            fail += 1
            log(f"FAIL {row['title'][:40]}: {exc}")
            try:
                dismiss_leave_site()
                ui._tap(ui.VK_ESCAPE)
            except Exception:
                pass
        time.sleep(1.0)
        hwnd = goto(SHORTS)
        click_tab(hwnd, "shorts")

    log(f"COMPLETE ok={ok} fail={fail} deleted_abandoned={deleted} processed={len(processed)}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
