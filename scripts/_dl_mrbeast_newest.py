from __future__ import annotations
import logging, os, sys
from pathlib import Path
sys.path.insert(0, "src")
from speedclip.capture import download_video, list_channel_entries, load_processed, save_processed
from speedclip.logging_setup import setup_logging

ROOT = Path(".").resolve()
setup_logging(ROOT / "logs", name="speedclip_mrbeast_dl")
log = logging.getLogger("speedclip.mrbeast_dl")
processed = load_processed(ROOT / "data" / "processed.json")
entries = list_channel_entries("https://www.youtube.com/@MrBeast/videos", lookback=8)
log.info("Newest MrBeast: %s", [(e["id"], (e.get("title") or "")[:50]) for e in entries[:5]])
# Prefer newest; skip live; take 3 not already clipped
done = {k for k,v in (processed.get("videos") or {}).items() if v.get("status") in {"clipped","skipped_old","done"} and v.get("channel_id")=="mrbeast"}
# also skip if complete mp4 exists and was clipped - still download if only .part
picked = []
for e in entries:
    if e["id"] in done:
        continue
    if e.get("live_status") in {"is_live","is_upcoming"}:
        continue
    raw = ROOT / "data" / "channels" / "mrbeast" / "raw" / e["id"]
    mp4s = [p for p in raw.glob("*.mp4") if ".part" not in p.name] if raw.exists() else []
    if mp4s and mp4s[0].stat().st_size > 50_000_000:
        log.info("Already complete %s", e["id"])
        continue
    picked.append(e)
    if len(picked) >= 3:
        break

log.info("Will download %d: %s", len(picked), [(p["id"], p.get("title")) for p in picked])
for e in picked:
    dest = ROOT / "data" / "channels" / "mrbeast" / "raw" / e["id"]
    log.info("DOWNLOAD %s | %s", e["id"], e.get("title"))
    try:
        info = download_video(e["url"], dest, fmt="1080", download_chat=False)
        processed.setdefault("videos", {})[e["id"]] = {
            "status": "downloaded",
            "channel_id": "mrbeast",
            "title": e.get("title"),
            "path": info["video_path"],
        }
        save_processed(ROOT / "data" / "processed.json", processed)
        log.info("DONE %s -> %s", e["id"], info["video_path"])
    except Exception as ex:
        log.exception("FAIL %s: %s", e["id"], ex)
log.info("MrBeast download batch finished")
