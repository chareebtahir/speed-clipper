"""Titles, descriptions, tags per platform + credit line."""
from __future__ import annotations

import logging
from typing import Any

from .from_transcript import pack_from_transcript

log = logging.getLogger("speedclip.package")


def generate_packaging(
    candidate: dict[str, Any],
    llm,
    cfg: dict[str, Any],
    channel_name: str,
    credit_line: str,
    source_url: str,
) -> dict[str, Any]:
    platforms = (cfg.get("packaging") or {}).get("platforms") or [
        "youtube_shorts",
        "instagram",
        "tiktok",
        "facebook",
    ]
    n_titles = int((cfg.get("packaging") or {}).get("title_options", 3))
    bilingual = bool((cfg.get("packaging") or {}).get("bilingual_prompts", True) or (cfg.get("llm") or {}).get("bilingual", True))
    script = candidate.get("caption_script") or "roman_hinglish"
    moment = candidate.get("moment_type") or "highlight"
    system = (
        "You write packaging for viral YouTube Shorts / Reels / TikTok clip channels. "
        "Titles must sound like top IShowSpeed/Ducky clip pages: curiosity + reaction, "
        "not vague summaries. No fake events. Honest energy. JSON only."
    )
    prompt = f"""Create packaging for a clip from {channel_name}.
Bilingual mode: {bilingual} | preferred script: {script} | moment_type: {moment}

Hook on screen: {candidate.get('hook_on_screen')}
Why picked: {candidate.get('pick_reason')}
Risk flags: {candidate.get('risk_flags')}
Transcript excerpt:
{candidate.get('transcript_excerpt', '')[:800]}

Needs:
- {n_titles} Shorts titles (<=60 chars). Patterns that work:
  "Speed tries X and fails", "He said WHAT to Serena?", "First time holding a racket"
  Avoid weak titles like "Tennis Anger" or "Speed Nervousness".
- description: 1 hook sentence + 1 context sentence, then MUST include exactly:
  "{credit_line}"
  and Source: {source_url}
- 5-8 searchable tags (no spaces in hashtag-style tags for IG/TikTok variants)
- per-platform variants for: {platforms}
  (instagram/tiktok/facebook: caption + hashtags; youtube_shorts: title + description + tags)

Respond ONLY:
{{
  "title_options": ["...","...","..."],
  "description": "...",
  "tags": ["..."],
  "platforms": {{
    "youtube_shorts": {{"title":"...","description":"...","tags":["..."]}},
    "instagram": {{"caption":"...","hashtags":["..."]}},
    "tiktok": {{"caption":"...","hashtags":["..."]}},
    "facebook": {{"caption":"...","hashtags":["..."]}}
  }}
}}
"""
    try:
        data = llm.complete_json(prompt, system=system)
    except Exception as e:
        log.warning("Packaging LLM failed: %s", e)
        data = {}

    spoken = pack_from_transcript(
        {
            **candidate,
            "channel_name": channel_name,
            "credit_line": credit_line,
            "source_url": source_url,
        }
    )
    titles = data.get("title_options") or [spoken["title"], f"{channel_name}: {spoken['title']}"[:80]]
    titles = [str(t)[:80] for t in titles[:n_titles]]
    while len(titles) < n_titles:
        titles.append(spoken["title"][:80])

    desc = data.get("description") or spoken["description"]
    if credit_line not in desc:
        desc = desc.rstrip() + f"\n\n{credit_line}\nSource: {source_url}"

    tags = data.get("tags") or spoken["tags"]
    platforms_meta = data.get("platforms") or {}
    # Ensure youtube has credit and is about THIS clip, not a shared fallback.
    yt = platforms_meta.get("youtube_shorts") or {
        "title": titles[0],
        "description": desc,
        "tags": tags,
    }
    if not data.get("title_options"):
        yt["title"] = spoken["title"]
        yt["description"] = spoken["description"]
        yt["tags"] = spoken["tags"]
    if credit_line not in (yt.get("description") or ""):
        yt["description"] = (yt.get("description") or desc).rstrip() + f"\n\n{credit_line}\nSource: {source_url}"
    platforms_meta["youtube_shorts"] = yt

    return {
        "title_options": titles,
        "description": desc,
        "tags": tags[:8],
        "platforms": platforms_meta,
        "selected_title_index": 0,
    }
