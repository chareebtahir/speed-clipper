from __future__ import annotations
import logging, sys
from pathlib import Path
sys.path.insert(0, "src")
from speedclip.capture import download_video, list_channel_entries, load_processed, save_processed
from speedclip.logging_setup import setup_logging

ROOT = Path(".").resolve()
setup_logging(ROOT / "logs", name="speedclip_prefetch")
log = logging.getLogger("speedclip.prefetch")
processed = load_processed(ROOT / "data" / "processed.json")
done = {k for k,v in (processed.get("videos") or {}).items() if v.get("status") in {"clipped","skipped_old","done"}}
for meta in (ROOT/"output"/"approved").glob("*/*/meta.json"):
    try:
        import json
        vid = json.loads(meta.read_text(encoding="utf-8")).get("video_id")
        if vid: done.add(vid)
    except Exception:
        pass

targets = [
    ("ishowspeed", "https://www.youtube.com/@IShowSpeed/videos", 2),
    ("mrbeast", "https://www.youtube.com/@MrBeast/videos", 2),
]
for cid, url, n in targets:
    entries = list_channel_entries(url, lookback=40)
    picked = []
    for e in entries:
        if e["id"] in done: continue
        if e.get("live_status") in {"is_live","is_upcoming"}: continue
        raw = ROOT / "data" / "channels" / cid / "raw" / e["id"]
        mp4s = [p for p in raw.glob("*.mp4") if ".part" not in p.name and p.stat().st_size > 50_000_000] if raw.exists() else []
        if mp4s:
            log.info("Already ready %s %s", cid, e["id"])
            continue
        picked.append(e)
        if len(picked) >= n: break
    log.info("%s prefetch %s", cid, [(p["id"], (p.get("title") or "")[:50]) for p in picked])
    for e in picked:
        dest = ROOT / "data" / "channels" / cid / "raw" / e["id"]
        log.info("DOWNLOAD %s | %s | %s", cid, e["id"], e.get("title"))
        try:
            info = download_video(e["url"], dest, fmt="1080", download_chat=False)
            processed.setdefault("videos", {})[e["id"]] = {
                "status": "downloaded", "channel_id": cid,
                "title": e.get("title"), "path": info["video_path"],
            }
            save_processed(ROOT / "data" / "processed.json", processed)
            log.info("DONE %s %s", cid, e["id"])
        except Exception as ex:
            log.exception("FAIL %s %s: %s", cid, e["id"], ex)
log.info("prefetch finished")
