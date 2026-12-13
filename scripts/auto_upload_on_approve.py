"""Watch output/approved and auto-upload+schedule each new Short via Studio UI.

Tied to the clipping factory (SPEEDCLIP_AUTO_APPROVE=1):
  clip rendered → approved → this watcher uploads with
  emoji + keyword title + #Shorts hashtags, tags, and next 1–4 PM PKT slot.

Requires signed-in Chrome YouTube Studio (Profile 4 / zs).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

os.environ.setdefault("PYTHONUNBUFFERED", "1")

import schedule_approved as s  # noqa: E402
import watch_studio_upload as ui  # noqa: E402
from _batch_remaining import mark_fail, mark_ok, upload_one  # noqa: E402
from _studio_helpers import dismiss_leave_site, studio  # noqa: E402
from speedclip.hub.progress import write_progress  # noqa: E402
from speedclip.logging_setup import setup_logging  # noqa: E402
from speedclip import dedupe  # noqa: E402

import logging

log = logging.getLogger("speedclip.auto_upload")


def remaining(state: dict, cooldown: dict[str, float], cooldown_s: float) -> list[dict]:
    done = set(state.get("scheduled") or [])
    moments = dedupe.uploaded_moments(ROOT)
    inflight = dedupe.inflight(ROOT)
    now = time.time()
    clips = []
    for c in s.unique_approved():
        cid = c["clip_id"]
        if dedupe.youtube_paused(ROOT):
            continue
        if cid in done or f"youtube:{cid}" in inflight:
            continue
        if dedupe.duplicate_of(ROOT, "youtube", c, moments):
            continue
        until = cooldown.get(cid, 0)
        if until > now:
            continue
        clips.append(c)
    return clips


def studio_ready() -> bool:
    try:
        hwnd = studio()
        ui.focus(hwnd)
        return True
    except Exception:
        return False


def process_one(clip: dict, cooldown: dict[str, float], cooldown_s: float) -> bool:
    state = s.load_state()
    slots = s.next_slots(1, state.get("used_slots") or [])
    if not slots:
        raise RuntimeError("No free 1–4 PM PKT schedule slots in horizon — extend next_slots")
    when = slots[0]
    log.info(
        "UPLOAD %s | %s | %s PKT",
        clip["clip_id"],
        clip["title"][:60],
        when.strftime("%Y-%m-%d %H:%M"),
    )
    write_progress(
        ROOT,
        active=True,
        stage="uploading",
        channel=clip.get("channel") or "",
        message=f"Studio upload: {clip['title'][:70]}",
        error="",
    )
    try:
        dedupe.begin_upload(ROOT, "youtube", clip["clip_id"])
        upload_one(clip, when)
        # Ensure tags even if Show more was needed
        try:
            hwnd = studio()
            s._fill_tags(hwnd, clip.get("tags") or [])
        except Exception as tag_exc:
            log.warning("tags soft-fail: %s", tag_exc)
        mark_ok(clip, when)
        dedupe.record_upload(ROOT, "youtube", clip)
        dedupe.end_upload(ROOT, "youtube", clip["clip_id"])
        cooldown.pop(clip["clip_id"], None)
        log.info("OK %s @ %s PKT", clip["title"][:50], when.strftime("%Y-%m-%d %H:%M"))
        write_progress(
            ROOT,
            active=True,
            stage="scheduled",
            channel=clip.get("channel") or "",
            message=f"Scheduled {when.strftime('%Y-%m-%d %H:%M')} PKT · {clip['title'][:50]}",
            error="",
        )
        return True
    except Exception as exc:
        # Record failure but allow retry after cooldown (don't permanently skip)
        dedupe.end_upload(ROOT, "youtube", clip["clip_id"])
        if dedupe.youtube_limit_hit(str(exc)):
            dedupe.mark_youtube_paused(ROOT, str(exc))
            log.error("YouTube daily limit hit — pausing YouTube uploads for 20 hours")
        mark_fail(clip["clip_id"], str(exc))
        st = s.load_state()
        st["skipped"] = [x for x in (st.get("skipped") or []) if x != clip["clip_id"]]
        s.save_state(st)
        cooldown[clip["clip_id"]] = time.time() + cooldown_s
        log.error("FAIL %s: %s (retry in %.0fs)", clip["clip_id"], exc, cooldown_s)
        write_progress(
            ROOT,
            active=True,
            stage="upload_error",
            channel=clip.get("channel") or "",
            message=f"Upload failed: {clip['clip_id']}",
            error=str(exc)[:300],
        )
        try:
            dismiss_leave_site()
        except Exception:
            pass
        return False


def loop(poll_s: float, idle_s: float, once: bool) -> int:
    setup_logging(ROOT / "logs", name="speedclip_auto_upload")
    ui.setup_log(ROOT)
    ok = fail = 0
    cooldown: dict[str, float] = {}
    log.info(
        "Auto-upload watcher started (poll=%.0fs). Waiting for approved Shorts…",
        poll_s,
    )
    write_progress(
        ROOT,
        active=True,
        stage="upload_watch",
        message="Watching approved/ for Studio auto-upload + schedule",
        error="",
    )

    while True:
        state = s.load_state()
        clips = remaining(state, cooldown, idle_s)
        if not clips:
            if once:
                log.info("COMPLETE ok=%s fail=%s (nothing pending)", ok, fail)
                return 0 if fail == 0 else 1
            time.sleep(poll_s)
            continue

        if not studio_ready():
            log.warning("YouTube Studio Chrome not found — waiting (Profile 4 / zs must stay signed in)")
            write_progress(
                ROOT,
                active=True,
                stage="upload_wait_studio",
                message="Waiting for signed-in YouTube Studio Chrome…",
                error="",
            )
            time.sleep(max(poll_s, 15))
            continue

        clip = clips[0]
        if process_one(clip, cooldown, idle_s):
            ok += 1
        else:
            fail += 1
            time.sleep(min(idle_s, 5))

        if once:
            log.info("ONCE done ok=%s fail=%s remaining≈%s", ok, fail, max(0, len(clips) - 1))
            return 0 if fail == 0 else 1
        time.sleep(0.4)


def main() -> int:
    ap = argparse.ArgumentParser(description="Auto upload+schedule approved Shorts via Studio UI")
    ap.add_argument("--poll", type=float, default=20.0, help="Seconds between scans when idle")
    ap.add_argument("--idle", type=float, default=8.0, help="Backoff after a failure")
    ap.add_argument("--once", action="store_true", help="Process pending then exit (no watch loop)")
    args = ap.parse_args()
    if not dedupe.acquire_uploader_lock(ROOT):
        print("Another uploader is already running — exiting so nothing is uploaded twice.")
        return 0
    dedupe.sync_moments(ROOT)
    return loop(poll_s=args.poll, idle_s=args.idle, once=args.once)


if __name__ == "__main__":
    raise SystemExit(main())
