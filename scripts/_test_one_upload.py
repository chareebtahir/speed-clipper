"""Upload one Short, dump UI at each step, schedule it — for debugging visibility."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _finish_drafts import _advance, _schedule, _type_fields, _wait_title
from post_next import _close_popups

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dump(name: str) -> list[dict]:
    hwnd = s.studio_hwnd()
    items = ui.controls(hwnd)
    lines = [
        f"{it.get('type')} | {it.get('x')},{it.get('y')} | {it.get('name')}"
        for it in items
        if 150 < it.get("y", 0) < 950
    ]
    (ROOT / "output" / f"step_{name}.txt").write_text("\n".join(lines), encoding="utf-8")
    log(f"dumped step_{name}.txt ({len(lines)})")
    for line in lines:
        low = line.lower()
        if any(
            k in low
            for k in (
                "schedule",
                "public",
                "private",
                "visibility",
                "expand",
                "jan",
                "feb",
                "mar",
                "apr",
                "may",
                "jun",
                "jul",
                "aug",
                "sep",
                "oct",
                "nov",
                "dec",
                "pm",
                "am",
                "next",
                "title",
                "radio",
                "publish",
                "save",
            )
        ):
            log("  " + line)
    return items


def dismiss_pickers() -> None:
    for _ in range(5):
        closed = False
        for hwnd, title, cls in ui._windows():
            t = (title or "").lower()
            if cls == "#32770" or t in {"open", "open file", "choose file to upload"} or t.startswith("open"):
                if "remote desktop" in t:
                    continue
                ui.user32.SetForegroundWindow(hwnd)
                time.sleep(0.2)
                ui._tap(ui.VK_ESCAPE)
                closed = True
                time.sleep(0.4)
        if not closed:
            break
    ui._tap(ui.VK_ESCAPE)
    time.sleep(0.4)


def main() -> int:
    ui.setup_log(ROOT)
    dismiss_pickers()
    state = s.load_state()
    done = set(state.get("scheduled") or [])
    clips = [c for c in s.unique_approved() if c["clip_id"] not in done]
    if not clips:
        log("nothing left")
        return 0
    clip = clips[0]
    when = s.next_slots(1, state.get("used_slots") or [])[0]
    log(f"TEST {clip['clip_id']} | {clip['title'][:60]} | {when}")

    dismiss_pickers()
    ui.open_url(ui.UPLOAD_URL)
    btn = None
    for _ in range(40):
        hwnd = s.studio_hwnd()
        ui.focus(hwnd)
        _close_popups(hwnd)
        btn = ui.find_control(ui.controls(hwnd), "select files", type_name="Button")
        if btn:
            break
        time.sleep(0.8)
    dump("picker")
    if not btn:
        raise SystemExit("no select files")
    hwnd = s.studio_hwnd()
    ui.click(btn["x"] + btn["w"] // 2, btn["y"] + btn["h"] // 2)
    ui.choose_file(Path(clip["video"]), timeout=45)
    time.sleep(2)
    hwnd = s.studio_hwnd()
    ui.focus(hwnd)
    _wait_title(hwnd)
    dump("details")
    _type_fields(hwnd, clip)
    dump("after_title")
    _advance(hwnd)
    time.sleep(1.5)
    dump("after_next1")
    # maybe checks page — next again
    _advance(hwnd)
    time.sleep(1.0)
    dump("visibility")
    try:
        _schedule(hwnd, when)
        log("SCHEDULE OK")
    except Exception as exc:
        log(f"SCHEDULE FAIL: {exc}")
        dump("schedule_fail")
        return 1

    done.add(clip["clip_id"])
    state["scheduled"] = sorted(done)
    stamp = when.strftime("%Y-%m-%d %H:%M")
    state.setdefault("used_slots", []).append(stamp)
    state["last"] = {"title": clip["title"], "when": stamp + " PKT", "clip_id": clip["clip_id"]}
    s.save_state(state)
    log(f"OK scheduled {stamp} PKT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
