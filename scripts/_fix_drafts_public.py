"""Delete abandoned uploads; set all Scheduled Speed Shorts to Public; fill descriptions."""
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


def focus() -> int:
    hwnd = studio()
    ui.focus(hwnd)
    user32.ShowWindow(hwnd, 3)
    time.sleep(0.3)
    return studio()


def goto(url: str) -> int:
    hwnd = focus()
    ui.set_clipboard(url)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(url)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.0)
    return focus()


def click_tab(label: str) -> None:
    hwnd = studio()
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "TabItem" and name.startswith(label) and 250 < item.get("y", 0) < 520:
            ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
            time.sleep(1.2)
            return


def dismiss_dialog() -> None:
    dismiss_leave_site()
    for item in ui.controls(studio()):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "Button" and name == "cancel" and 800 < item.get("y", 0) < 980:
            ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
            time.sleep(0.5)
            return
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.4)


def delete_abandoned() -> int:
    hwnd = goto(CONTENT)
    click_tab("videos")
    deleted = 0
    for _ in range(10):
        hwnd = studio()
        btn = None
        for item in ui.controls(hwnd):
            name = (item.get("name") or "").strip().lower()
            if item.get("type") == "Button" and name == "delete video" and 450 < item.get("y", 0) < 950:
                btn = item
                break
        if not btn:
            break
        log(f"DELETE abandoned y={btn.get('y')}")
        ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
        time.sleep(1.0)
        # confirm: checkboxes then Delete
        for item in ui.controls(studio()):
            if item.get("type") == "CheckBox" and 300 < item.get("y", 0) < 900:
                ui.click(item["x"] + 8, item["y"] + 8)
                time.sleep(0.2)
        confirmed = False
        for item in ui.controls(studio()):
            name = (item.get("name") or "").strip().lower()
            if item.get("type") == "Button" and name in {"delete", "delete forever"}:
                ui.click(item["x"] + item["w"] // 2, item["y"] + item["h"] // 2)
                time.sleep(1.6)
                confirmed = True
                deleted += 1
                break
        if not confirmed:
            dismiss_dialog()
            break
    return deleted


def first_scheduled_cell():
    items = ui.controls(studio())
    # Topmost exact "Scheduled" visibility cell (column ~x 1200+)
    cells = []
    for it in items:
        n = (it.get("name") or "").strip().lower()
        y = it.get("y", 0)
        x = it.get("x", 0)
        if it.get("type") == "DataItem" and n == "scheduled" and 500 < y < 1500 and x > 1100:
            cells.append(it)
    if not cells:
        return None
    cell = sorted(cells, key=lambda it: it.get("y", 0))[0]
    y = cell.get("y", 0)
    title = ""
    select = None
    for it in items:
        n = it.get("name") or ""
        if it.get("type") == "DataItem" and n.lower().startswith("select ") and abs(it.get("y", 0) - y) < 45:
            title = n[7:]
            select = it
            break
    return {"title": title or f"row@{y}", "cell": cell, "select": select}


def make_public(row: dict) -> bool:
    cell = row["cell"]
    ui.click(cell["x"] + 40, cell["y"] + max(cell.get("h", 24) // 2, 10))
    time.sleep(1.0)

    # Open Save or publish menu
    opened = False
    for it in ui.controls(studio()):
        name = (it.get("name") or "").strip().lower()
        if "save or publish" in name:
            ui.click(it["x"] + 50, it["y"] + max(it.get("h", 20) // 2, 8))
            time.sleep(0.9)
            opened = True
            break
    if not opened:
        log("Save or publish menu missing")
        dismiss_dialog()
        return False

    # Public radio
    pub = None
    for it in ui.controls(studio()):
        name = (it.get("name") or "").strip().lower()
        if it.get("type") == "RadioButton" and name == "public" and 400 < it.get("y", 0) < 900:
            pub = it
            break
    if not pub:
        log("Public radio missing")
        dismiss_dialog()
        return False
    ui.click(pub["x"] + 14, pub["y"] + pub["h"] // 2)
    time.sleep(0.7)

    # Save (private/unlisted) or Publish (public)
    for prefer in ("publish", "save"):
        for it in ui.controls(studio()):
            name = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and name == prefer and 750 < it.get("y", 0) < 980 and it.get("x", 0) > 1500:
                ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
                time.sleep(1.6)
                for it2 in ui.controls(studio()):
                    n2 = (it2.get("name") or "").strip().lower()
                    if it2.get("type") == "Button" and n2 in {"publish", "confirm"} and 700 < it2.get("y", 0) < 1000:
                        ui.click(it2["x"] + it2["w"] // 2, it2["y"] + it2["h"] // 2)
                        time.sleep(1.0)
                        break
                return True
    log("Publish/Save button missing")
    dismiss_dialog()
    return False


def match_clip(title: str):
    title_l = title.lower()
    plain = "".join(ch for ch in title_l if ch.isascii())
    for c in s.unique_approved():
        cp = "".join(ch for ch in c["title"].lower() if ch.isascii())
        if cp[:22] and cp[:22] in plain:
            return c
        if c["title"][2:20].lower() in title_l:
            return c
    return None


def fill_description_if_needed(row_title: str) -> None:
    clip = match_clip(row_title)
    if not clip:
        return
    # Find public/speed row and open details
    target = None
    for it in ui.controls(studio()):
        n = it.get("name") or ""
        if it.get("type") == "DataItem" and n.lower().startswith("select ") and row_title[:26].lower() in n.lower():
            target = it
            break
    if not target:
        return
    y = target.get("y", 0)
    # Details button near row
    opened = False
    for it in ui.controls(studio()):
        name = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and name in {"details", "edit"} and abs(it.get("y", 0) - y) < 55:
            ui.click(it["x"] + 8, it["y"] + it["h"] // 2)
            opened = True
            break
    if not opened:
        ui.click(target["x"] + 180, y + 16)
    time.sleep(2.0)
    try:
        _wait_title(studio())
        _type_fields(studio(), clip)
        # Save
        for it in ui.controls(studio()):
            name = (it.get("name") or "").strip().lower()
            if it.get("type") == "Button" and name == "save" and it.get("x", 0) > 1000:
                ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
                time.sleep(1.4)
                break
        else:
            # close editor
            for it in ui.controls(studio()):
                name = (it.get("name") or "").strip().lower()
                if it.get("type") == "Button" and name in {"close", "done"} and it.get("y", 0) < 250:
                    ui.click(it["x"] + it["w"] // 2, it["y"] + it["h"] // 2)
                    time.sleep(0.8)
                    break
    except Exception as exc:
        log(f"desc soft-fail: {exc}")
        ui._tap(ui.VK_ESCAPE)
        time.sleep(0.5)


def count_scheduled() -> int:
    n = 0
    for it in ui.controls(studio()):
        name = (it.get("name") or "").strip().lower()
        if it.get("type") == "DataItem" and name == "scheduled" and 500 < it.get("y", 0) < 1700:
            n += 1
    return n


def main() -> int:
    ui.setup_log(ROOT)
    deleted = delete_abandoned()
    log(f"deleted_abandoned={deleted}")

    hwnd = goto(SHORTS)
    click_tab("shorts")
    ok = fail = 0
    seen = set()
    stagnant = 0

    while True:
        hwnd = focus()
        before = count_scheduled()
        row = first_scheduled_cell()
        if not row:
            # scroll for more
            ui.user32.SetCursorPos(900, 700)
            for _ in range(5):
                ui.user32.mouse_event(0x0800, 0, 0, -480, 0)
                time.sleep(0.15)
            time.sleep(0.7)
            row = first_scheduled_cell()
            if not row:
                stagnant += 1
                if stagnant >= 3:
                    break
                hwnd = goto(SHORTS)
                click_tab("shorts")
                continue

        key = row["title"][:45]
        if key in seen:
            # already tried this one — scroll past
            ui.user32.SetCursorPos(900, 700)
            ui.user32.mouse_event(0x0800, 0, 0, -720, 0)
            time.sleep(0.5)
            stagnant += 1
            if stagnant >= 5:
                break
            continue

        seen.add(key)
        log(f"PUBLIC {before} left | {row['title'][:55]}")
        try:
            if make_public(row):
                ok += 1
                log(f"OK public {row['title'][:50]}")
                stagnant = 0
            else:
                fail += 1
                log(f"FAIL public {row['title'][:50]}")
                stagnant += 1
        except Exception as exc:
            fail += 1
            log(f"FAIL {row['title'][:40]}: {exc}")
            dismiss_dialog()
            stagnant += 1

        # refresh list each few items
        if (ok + fail) % 4 == 0:
            hwnd = goto(SHORTS)
            click_tab("shorts")
        time.sleep(0.8)
        if stagnant >= 6:
            break

    log(f"COMPLETE ok={ok} fail={fail} deleted_abandoned={deleted} tried={len(seen)}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
