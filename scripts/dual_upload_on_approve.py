"""Upload each approved Short to YouTube Studio (schedule 1–4 PM PKT).

Default is YouTube-only. Optional --platforms both|tiktok keeps the old dual path.
- YouTube: continue from output/schedule_state.json (already-scheduled clips skip YT).
- Never twice: one uploader process at a time, same-moment duplicates skipped,
  interrupted uploads held for a manual check (see speedclip.dedupe).

Chrome Profile 4 / zs must stay signed into YouTube Studio.
"""
from __future__ import annotations

import argparse
import logging
import os
import shutil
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
import tiktok_ui_upload as tt  # noqa: E402
from speedclip import dedupe  # noqa: E402

log = logging.getLogger("speedclip.dual_upload")
PLATFORMS = {"youtube"}


def delete_local_video(clip: dict) -> list[str]:
    """Remove rendered video file(s) for this clip after both platforms succeed."""
    removed: list[str] = []
    video = Path(clip["video"])
    folder = video.parent if video.exists() else Path(clip.get("meta") or "").parent
    candidates = []
    if video.exists():
        candidates.append(video)
    if folder and folder.exists():
        for pat in ("*.mp4", "*.mov", "*.webm", "*.mkv"):
            candidates.extend(folder.glob(pat))
    seen = set()
    for path in candidates:
        key = str(path.resolve())
        if key in seen:
            continue
        seen.add(key)
        try:
            path.unlink(missing_ok=True)
            removed.append(str(path))
            log.info("DELETED %s", path)
        except OSError as exc:
            log.warning("delete failed %s: %s", path, exc)
    # Mark meta if present
    meta_path = Path(clip.get("meta") or "")
    if meta_path.exists():
        try:
            import json

            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["status"] = "uploaded_both_deleted"
            meta["local_video_deleted"] = True
            meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        except Exception as exc:
            log.warning("meta update failed: %s", exc)
    st = tt.load_state()
    deleted = set(st.get("deleted") or [])
    deleted.add(clip["clip_id"])
    st["deleted"] = sorted(deleted)
    tt.save_state(st)
    return removed


def studio_ready() -> bool:
    try:
        hwnd = studio()
        ui.focus(hwnd)
        return True
    except Exception:
        return False


_warned: set[str] = set()


def platform_status(clip: dict, platform: str, done_ids: set[str], moments: dict, inflight: dict) -> str:
    """'done' (already posted), 'blocked' (would be a duplicate / needs manual check), or 'todo'."""
    cid = clip["clip_id"]
    if cid in done_ids:
        return "done"
    if f"{platform}:{cid}" in inflight:
        if f"i:{platform}:{cid}" not in _warned:
            _warned.add(f"i:{platform}:{cid}")
            log.warning("HOLD %s on %s: earlier upload was interrupted — check it, then mark it in the app", cid, platform)
        return "blocked"
    dup = dedupe.duplicate_of(ROOT, platform, clip, moments)
    if dup:
        if f"d:{platform}:{cid}" not in _warned:
            _warned.add(f"d:{platform}:{cid}")
            log.info("SKIP %s on %s: same moment already uploaded as %s", cid, platform, dup)
        return "blocked"
    return "todo"


def process_one(clip: dict, cooldown: dict[str, float], cooldown_s: float) -> bool:
    cid = clip["clip_id"]
    yt_state = s.load_state()
    tt_state = tt.load_state()
    moments = dedupe.uploaded_moments(ROOT)
    inflight = dedupe.inflight(ROOT)
    yt = platform_status(clip, "youtube", set(yt_state.get("scheduled") or []), moments, inflight)
    tt_st = platform_status(clip, "tiktok", set(tt_state.get("uploaded") or []), moments, inflight)
    if "youtube" not in PLATFORMS or dedupe.youtube_paused(ROOT):
        yt = "skip"
    if "tiktok" not in PLATFORMS:
        tt_st = "skip"
    yt_done = yt != "todo"
    tt_done = tt_st != "todo"
    already_deleted = cid in set(tt_state.get("deleted") or [])

    if yt == "done" and tt_st == "done":
        if not already_deleted and Path(clip["video"]).exists():
            delete_local_video(clip)
        return True
    if yt_done and tt_done:
        return True

    ok = True
    active = ""
    yt_posted = yt == "done"
    tt_posted = tt_st == "done"
    try:
        if not yt_done:
            if not studio_ready():
                raise RuntimeError("YouTube Studio Chrome not found")
            slots = s.next_slots(1, yt_state.get("used_slots") or [])
            if not slots:
                raise RuntimeError("No free YouTube 1–4 PM PKT slots")
            when = slots[0]
            log.info(
                "YT UPLOAD %s | %s | %s PKT",
                cid,
                (clip.get("title") or "")[:55],
                when.strftime("%Y-%m-%d %H:%M"),
            )
            write_progress(
                ROOT,
                active=True,
                stage="uploading_youtube",
                channel=clip.get("channel") or "",
                message=f"YouTube: {clip.get('title', '')[:70]}",
                error="",
            )
            active = "youtube"
            dedupe.begin_upload(ROOT, "youtube", cid)
            upload_one(clip, when)
            try:
                s._fill_tags(studio(), clip.get("tags") or [])
            except Exception as tag_exc:
                log.warning("YT tags soft-fail: %s", tag_exc)
            mark_ok(clip, when)
            dedupe.record_upload(ROOT, "youtube", clip)
            dedupe.end_upload(ROOT, "youtube", cid)
            active = ""
            yt_done = yt_posted = True
            log.info("YT OK %s @ %s PKT", (clip.get("title") or "")[:45], when.strftime("%Y-%m-%d %H:%M"))

        if not tt_done:
            write_progress(
                ROOT,
                active=True,
                stage="uploading_tiktok",
                channel=clip.get("channel") or "",
                message=f"TikTok: {clip.get('title', '')[:70]}",
                error="",
            )
            active = "tiktok"
            dedupe.begin_upload(ROOT, "tiktok", cid)
            tt.upload_one_tiktok(clip)
            tt.mark_tiktok_ok(cid)
            dedupe.record_upload(ROOT, "tiktok", clip)
            dedupe.end_upload(ROOT, "tiktok", cid)
            active = ""
            tt_done = tt_posted = True
            log.info("TT OK %s", cid)

        if yt_posted and tt_posted:
            delete_local_video(clip)
            write_progress(
                ROOT,
                active=True,
                stage="dual_uploaded",
                channel=clip.get("channel") or "",
                message=f"Both OK + deleted local · {cid}",
                error="",
            )
        cooldown.pop(cid, None)
        return True
    except Exception as exc:
        ok = False
        if active:
            dedupe.end_upload(ROOT, active, cid)
        if dedupe.youtube_limit_hit(str(exc)):
            dedupe.mark_youtube_paused(ROOT, str(exc))
            log.error("YouTube daily limit hit — YouTube uploads paused for 20 hours. TikTok can keep going.")
        if not yt_done:
            mark_fail(cid, f"YT: {exc}")
            st = s.load_state()
            st["skipped"] = [x for x in (st.get("skipped") or []) if x != cid]
            s.save_state(st)
        if not tt_done:
            tt.mark_tiktok_fail(cid, str(exc))
        cooldown[cid] = time.time() + cooldown_s
        log.error("FAIL %s: %s (retry in %.0fs)", cid, exc, cooldown_s)
        write_progress(
            ROOT,
            active=True,
            stage="upload_error",
            channel=clip.get("channel") or "",
            message=f"Dual upload failed: {cid}",
            error=str(exc)[:300],
        )
        try:
            dismiss_leave_site()
        except Exception:
            pass
        return False


def remaining(cooldown: dict[str, float], cooldown_s: float) -> list[dict]:
    yt_done = set(s.load_state().get("scheduled") or [])
    tt_state = tt.load_state()
    tt_done = set(tt_state.get("uploaded") or [])
    deleted = set(tt_state.get("deleted") or [])
    moments = dedupe.uploaded_moments(ROOT)
    inflight = dedupe.inflight(ROOT)
    now = time.time()
    need_yt: list[dict] = []
    need_tt: list[dict] = []
    need_delete: list[dict] = []
    for c in s.unique_approved():
        cid = c["clip_id"]
        if cooldown.get(cid, 0) > now:
            continue
        yt = platform_status(c, "youtube", yt_done, moments, inflight)
        if "youtube" not in PLATFORMS or dedupe.youtube_paused(ROOT):
            yt = "skip"
        if yt == "todo":
            need_yt.append(c)
            continue
        ttk = "skip" if "tiktok" not in PLATFORMS else platform_status(c, "tiktok", tt_done, moments, inflight)
        if ttk == "todo":
            need_tt.append(c)
        elif yt == "done" and ttk == "done" and cid not in deleted and Path(c["video"]).exists():
            need_delete.append(c)
    # Never block YouTube resume behind TikTok failures on already-scheduled clips
    return need_yt + need_tt + need_delete


def loop(poll_s: float, idle_s: float, once: bool) -> int:
    setup_logging(ROOT / "logs", name="speedclip_dual_upload")
    ui.setup_log(ROOT)
    ok = fail = 0
    cooldown: dict[str, float] = {}
    plat = "+".join(sorted(PLATFORMS)) or "none"
    log.info("Upload watcher started (%s). poll=%.0fs", plat, poll_s)
    write_progress(
        ROOT,
        active=True,
        stage="upload_watch",
        message=f"Watching approved/ for {plat}",
        error="",
    )
    while True:
        clips = remaining(cooldown, idle_s)
        if not clips:
            if once:
                log.info("COMPLETE ok=%s fail=%s", ok, fail)
                return 0 if fail == 0 else 1
            time.sleep(poll_s)
            continue
        clip = clips[0]
        if process_one(clip, cooldown, idle_s):
            ok += 1
        else:
            fail += 1
            time.sleep(min(idle_s, 8))
        if once:
            return 0 if fail == 0 else 1
        time.sleep(0.4)


def main() -> int:
    ap = argparse.ArgumentParser(description="Upload approved Shorts via Studio UI (YouTube by default)")
    ap.add_argument("--poll", type=float, default=20.0)
    ap.add_argument("--idle", type=float, default=90.0)
    ap.add_argument("--once", action="store_true")
    ap.add_argument(
        "--tiktok-from-zero",
        action="store_true",
        help="Retry all TikTok failures now (only used with --platforms both|tiktok)",
    )
    ap.add_argument("--platforms", default="youtube", choices=["both", "youtube", "tiktok"])
    args = ap.parse_args()
    global PLATFORMS
    PLATFORMS = {"youtube", "tiktok"} if args.platforms == "both" else {args.platforms}
    if not dedupe.acquire_uploader_lock(ROOT):
        print("Another uploader is already running — exiting so nothing is uploaded twice.")
        return 0
    dedupe.sync_moments(ROOT)
    if args.tiktok_from_zero:
        tt.reset_state()
        log.info("TikTok failures cleared — uploaded history kept")
    return loop(poll_s=args.poll, idle_s=args.idle, once=args.once)


if __name__ == "__main__":
    raise SystemExit(main())
