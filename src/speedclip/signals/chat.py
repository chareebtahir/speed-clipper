"""YouTube live chat replay — message-rate spikes and reaction words."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.signals.chat")


def load_chat_events(chat_path: str | Path | None) -> list[dict[str, Any]]:
    if not chat_path:
        return []
    path = Path(chat_path)
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    # yt-dlp live_chat is usually JSON lines (or a single JSON with replayChatItemAction)
    text = path.read_text(encoding="utf-8", errors="ignore").strip()
    if not text:
        return []
    try:
        # Try JSON lines first
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            ev = _extract_event(obj)
            if ev:
                events.append(ev)
        if events:
            return events
    except Exception:
        pass

    try:
        data = json.loads(text)
        if isinstance(data, list):
            for obj in data:
                ev = _extract_event(obj)
                if ev:
                    events.append(ev)
        elif isinstance(data, dict):
            for obj in data.get("events") or data.get("replayChatEvents") or []:
                ev = _extract_event(obj)
                if ev:
                    events.append(ev)
    except Exception as e:
        log.warning("Could not parse chat file %s: %s", path, e)
    return events


def _extract_event(obj: dict[str, Any]) -> dict[str, Any] | None:
    """Best-effort parse of yt-dlp live_chat JSON shapes."""
    # Common yt-dlp shape: replayChatItemAction → actions → addChatItemAction → item → liveChatTextMessageRenderer
    try:
        actions = obj.get("replayChatItemAction", {}).get("actions") or []
        offset_ms = obj.get("replayChatItemAction", {}).get("videoOffsetTimeMsec")
        for action in actions:
            item = (
                action.get("addChatItemAction", {})
                .get("item", {})
                .get("liveChatTextMessageRenderer")
            )
            if not item:
                continue
            runs = item.get("message", {}).get("runs") or []
            text = "".join(r.get("text", "") for r in runs if isinstance(r, dict))
            t = float(offset_ms) / 1000.0 if offset_ms is not None else None
            if t is None:
                return None
            return {"time": t, "text": text}
    except Exception:
        pass

    # Flat fallback
    if "time" in obj and "text" in obj:
        return {"time": float(obj["time"]), "text": str(obj["text"])}
    return None


def analyze_chat(
    chat_path: str | Path | None,
    duration: float,
    window_seconds: float,
    hop_seconds: float,
    reaction_words: list[str],
) -> dict[str, Any]:
    events = load_chat_events(chat_path)
    if not events:
        log.info("No chat events available")
        return {"available": False, "windows": []}

    reaction_re = re.compile(
        "|".join(re.escape(w) for w in reaction_words),
        re.IGNORECASE,
    )
    emoji_re = re.compile(
        "["
        "\U0001F300-\U0001F9FF"
        "\U00002700-\U000027BF"
        "\U0001F600-\U0001F64F"
        "]+",
        flags=re.UNICODE,
    )

    windows = []
    t = 0.0
    while t < duration:
        w_end = min(t + window_seconds, duration)
        in_win = [e for e in events if t <= e["time"] < w_end]
        rate = len(in_win) / max(1e-6, (w_end - t))
        reactions = sum(1 for e in in_win if reaction_re.search(e.get("text") or ""))
        emoji_floods = sum(1 for e in in_win if len(emoji_re.findall(e.get("text") or "")) >= 3)
        peak_time = t
        if in_win:
            # densest second
            buckets: dict[int, int] = {}
            for e in in_win:
                buckets[int(e["time"])] = buckets.get(int(e["time"]), 0) + 1
            peak_time = float(max(buckets, key=buckets.get))
        windows.append(
            {
                "start": t,
                "end": w_end,
                "msg_rate": rate,
                "reactions": reactions,
                "emoji_floods": emoji_floods,
                "peak_time": peak_time,
            }
        )
        t += hop_seconds

    rates = [w["msg_rate"] for w in windows] or [0.0]
    rmax = max(rates) or 1.0
    for w in windows:
        rate_n = w["msg_rate"] / rmax
        react_n = min(1.0, w["reactions"] / 10.0)
        emoji_n = min(1.0, w["emoji_floods"] / 5.0)
        w["score"] = float(0.55 * rate_n + 0.30 * react_n + 0.15 * emoji_n)

    log.info("Chat windows scored: %d (events=%d)", len(windows), len(events))
    return {"available": True, "windows": windows, "event_count": len(events)}
