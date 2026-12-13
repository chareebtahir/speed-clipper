"""Find Draft / Private / Abandoned rows across Videos + Shorts tabs."""
from __future__ import annotations

import sys
import time
import ctypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui
from _studio_helpers import studio

CONTENT = f"https://studio.youtube.com/channel/{ui.CHANNEL_ID}/videos/upload"


def go_content():
    hwnd = studio()
    ui.focus(hwnd)
    ctypes.windll.user32.ShowWindow(hwnd, 3)
    time.sleep(0.2)
    ui.set_clipboard(CONTENT)
    ui.hotkey(ui.VK_CONTROL, ui.VK_L)
    time.sleep(0.15)
    ui.hotkey(ui.VK_CONTROL, ui.VK_A)
    ui.paste_text(CONTENT)
    ui._tap(ui.VK_RETURN)
    time.sleep(3.0)
    return studio()


def click_tab(hwnd, label: str):
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        if item.get("type") == "TabItem" and name.startswith(label) and 250 < item.get("y", 0) < 520:
            ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
            time.sleep(1.4)
            return True
    return False


def open_visibility_filter(hwnd):
    # Click filter chip / Visibility filter if present
    for item in ui.controls(hwnd):
        name = (item.get("name") or "").strip().lower()
        y = item.get("y", 0)
        if 400 < y < 560 and item.get("type") in {"Button", "ComboBox"} and "visibility" in name:
            ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
            time.sleep(0.8)
            return True
        if 400 < y < 560 and item.get("type") == "Button" and name in {"filter", "filters"}:
            ui.click(item["x"] + 20, item["y"] + item["h"] // 2)
            time.sleep(0.8)
            return True
    return False


def collect_interesting(hwnd, tab: str):
    items = ui.controls(hwnd)
    # Build row map by y of "Select ..." items
    selects = []
    for it in items:
        n = it.get("name") or ""
        if it.get("type") == "DataItem" and n.lower().startswith("select ") and 500 < it.get("y", 0) < 1600:
            selects.append(it)
    out = []
    for sel in selects:
        y = sel.get("y", 0)
        nearby = []
        for it in items:
            if abs(it.get("y", 0) - y) < 40:
                nearby.append((it.get("type"), it.get("x", 0), (it.get("name") or "")[:80]))
        vis = " ".join(n for _t, _x, n in nearby).lower()
        flag = any(k in vis for k in ("draft", "private", "abandoned", "processing abandoned", "unlisted"))
        # Always keep if draft/private/abandoned; also keep Speed ones for report
        title = (sel.get("name") or "")[7:90]
        if flag or "speed" in title.lower() or "#shorts" in title.lower():
            out.append({"tab": tab, "y": y, "title": title, "vis": vis[:200], "flag": flag})
    return out


def main():
    hwnd = go_content()
    results = []
    for tab in ("videos", "shorts"):
        hwnd = studio()
        click_tab(hwnd, tab)
        hwnd = studio()
        # Try filter Draft
        open_visibility_filter(hwnd)
        time.sleep(0.3)
        # Click Draft option if menu open
        for it in ui.controls(hwnd):
            n = (it.get("name") or "").strip().lower()
            if n == "draft" and it.get("type") in {"MenuItem", "CheckBox", "ListItem", "Text", "Button"}:
                ui.click(it["x"] + 10, it["y"] + max(it.get("h", 10) // 2, 1))
                time.sleep(1.2)
                print("clicked draft filter")
                break
        hwnd = studio()
        rows = collect_interesting(hwnd, tab)
        print(f"\n=== {tab.upper()} rows={len(rows)} ===")
        for r in rows[:25]:
            mark = "NEED" if r["flag"] else "ok"
            print(f"[{mark}] y={r['y']} {r['title'][:70]}")
            if r["flag"]:
                print(f"       vis={r['vis'][:160]}")
        results.extend(rows)

    need = [r for r in results if r["flag"]]
    print(f"\nTOTAL_NEED={len(need)}")
    Path(__file__).resolve().parents[1].joinpath("output", "draft_scan.txt").write_text(
        "\n".join(f"{r['tab']}|{r['flag']}|{r['title']}|{r['vis']}" for r in results),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
