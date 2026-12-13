"""Nudge stuck upload processing, then click Schedule when it unlocks."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_approved as s
import watch_studio_upload as ui
from _studio_helpers import dismiss_leave_site, studio

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def dismiss_cancel() -> None:
    items = ui.controls(studio())
    names = " ".join((it.get("name") or "").lower() for it in items)
    if "cancel upload" not in names:
        return
    for it in items:
        if it.get("type") == "Button" and (it.get("name") or "").strip().lower() == "close":
            s._click_item(it)
            time.sleep(0.8)
            log("closed cancel dialog")
            return


def click_tab(name: str) -> bool:
    for it in ui.controls(studio()):
        if it.get("type") == "TabItem" and (it.get("name") or "").strip().lower() == name.lower():
            s._click_item(it)
            time.sleep(1.2)
            return True
    return False


def schedule_btn():
    for it in ui.controls(studio()):
        n = (it.get("name") or "").strip().lower()
        if it.get("type") == "Button" and n == "schedule" and it.get("x", 0) > 900 and 750 < it.get("y", 0) < 1050:
            return it
    return None


def status() -> str:
    return " ".join((it.get("name") or "").lower() for it in ui.controls(studio()))


def main() -> int:
    ui.setup_log(ROOT)
    ui.focus(studio())
    dismiss_cancel()

    # Nudge: Checks <-> Visibility to refresh processing state
    for i in range(3):
        log(f"nudge pass {i}")
        click_tab("Checks")
        time.sleep(2.0)
        dismiss_cancel()
        click_tab("Visibility")
        time.sleep(2.0)
        dismiss_cancel()
        names = status()
        log(f"status has_processing={'processing will begin' in names} checks_msg={'checks will begin' in names}")
        if "video scheduled" in names:
            break

    deadline = time.time() + 600
    while time.time() < deadline:
        dismiss_cancel()
        hwnd = studio()
        ui.focus(hwnd)
        names = status()
        if "video scheduled" in names or "got it" in names:
            try:
                s._confirm_scheduled(hwnd)
            except Exception:
                pass
            log("OK confirmed")
            ui._tap(ui.VK_ESCAPE)
            time.sleep(0.5)
            dismiss_leave_site()
            return 0
        btn = schedule_btn()
        if btn and "disabled while we prepare" not in names:
            # Still try even if tooltip text lingers in tree
            log("click Schedule")
            s._click_item(btn)
            time.sleep(2.0)
            try:
                s._confirm_scheduled(hwnd)
                log("OK scheduled")
                # mark kai lights clip
                state = s.load_state()
                for c in s.unique_approved():
                    if "lights in this house" in c["title"].lower() and c["clip_id"] not in (state.get("scheduled") or []):
                        done = set(state.get("scheduled") or [])
                        done.add(c["clip_id"])
                        state["scheduled"] = sorted(done)
                        stamp = "2027-01-12 14:00"
                        if stamp not in state.setdefault("used_slots", []):
                            state["used_slots"].append(stamp)
                        state["last"] = {"title": c["title"], "when": stamp + " PKT", "clip_id": c["clip_id"]}
                        s.save_state(state)
                        log(f"marked {c['clip_id']}")
                        break
                ui._tap(ui.VK_ESCAPE)
                time.sleep(0.5)
                dismiss_leave_site()
                return 0
            except Exception as exc:
                log(f"confirm fail: {exc}")
        else:
            log("still locked — waiting")
        time.sleep(8.0)

    log("TIMEOUT — leave dialog open for manual Schedule when processing unlocks")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
