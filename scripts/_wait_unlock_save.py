"""Wait until Save or Schedule unlocks on the open upload dialog, then click it."""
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


def main() -> int:
    ui.setup_log(ROOT)
    deadline = time.time() + 900  # 15 min
    while time.time() < deadline:
        hwnd = studio()
        ui.focus(hwnd)
        items = ui.controls(hwnd)
        names = " ".join((it.get("name") or "").lower() for it in items)
        if "cancel upload" in names:
            for it in items:
                if it.get("type") == "Button" and (it.get("name") or "").strip().lower() == "close":
                    s._click_item(it)
                    time.sleep(0.8)
                    break
        if "video scheduled" in names or "saved as private" in names or "got it" in names:
            try:
                s._confirm_scheduled(hwnd)
            except Exception:
                pass
            log("OK done")
            ui._tap(ui.VK_ESCAPE)
            dismiss_leave_site()
            return 0
        locked = "disabled while we prepare" in names or "processing will begin shortly" in names
        for prefer in ("schedule", "save"):
            for it in items:
                n = (it.get("name") or "").strip().lower()
                if it.get("type") == "Button" and n == prefer and it.get("x", 0) > 1500 and 750 < it.get("y", 0) < 1000:
                    log(f"try {prefer} locked={locked}")
                    s._click_item(it)
                    time.sleep(2.0)
                    names2 = " ".join((x.get("name") or "").lower() for x in ui.controls(studio()))
                    if "got it" in names2 or "video scheduled" in names2 or "saved" in names2:
                        try:
                            s._confirm_scheduled(studio())
                        except Exception:
                            pass
                        # mark lights clip
                        st = s.load_state()
                        for c in s.unique_approved():
                            if "lights in this house" in c["title"].lower() and c["clip_id"] not in (st.get("scheduled") or []):
                                done = set(st.get("scheduled") or [])
                                done.add(c["clip_id"])
                                st["scheduled"] = sorted(done)
                                stamp = "2027-01-12 14:00"
                                if stamp not in st.setdefault("used_slots", []):
                                    st["used_slots"].append(stamp)
                                st["last"] = {"title": c["title"], "when": stamp + " PKT", "clip_id": c["clip_id"]}
                                s.save_state(st)
                                log(f"marked {c['clip_id']}")
                                break
                        ui._tap(ui.VK_ESCAPE)
                        dismiss_leave_site()
                        log(f"OK via {prefer}")
                        return 0
        time.sleep(10)
    log("TIMEOUT still locked")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
