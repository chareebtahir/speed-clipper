"""Generate Shorts title / description / tags with Ollama."""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from .ollama_client import chat

logger = logging.getLogger("speed_clipper")


def _parse_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            return json.loads(text[start : end + 1])
        raise


def generate_clip_metadata(
    *,
    channel_name: str,
    source_title: str,
    highlight: dict[str, Any],
    model: str,
    base_url: str,
) -> dict[str, Any]:
    prompt = f"""Write YouTube Shorts packaging for this clip.

Channel: {channel_name}
Source video title: {source_title}
Highlight title: {highlight.get('title', '')}
Hook: {highlight.get('hook_sentence', '')}
Why it works: {highlight.get('virality_reason', '')}
Duration seconds: {float(highlight.get('end_time', 0)) - float(highlight.get('start_time', 0)):.1f}

Rules:
- title: under 70 characters, punchy, no emojis spam, include a hook
- description: 2-4 short lines, mention the original creator, include #Shorts
- tags: 5 to 8 relevant tags as an array of strings (no #)

Respond ONLY with JSON:
{{"title":"...","description":"...","tags":["..."]}}
"""
    try:
        raw = chat(prompt, model=model, base_url=base_url, format_json=True)
        data = _parse_json(raw)
    except Exception as e:
        logger.warning("Metadata LLM failed, using fallback: %s", e)
        data = {}

    title = str(data.get("title") or highlight.get("title") or "Viral Moment").strip()
    description = str(
        data.get("description")
        or (
            f"{highlight.get('hook_sentence', '')}\n\n"
            f"Clipped from {channel_name}: {source_title}\n\n#Shorts"
        )
    ).strip()
    tags = data.get("tags") or []
    if not isinstance(tags, list):
        tags = []
    tags = [str(t).lstrip("#").strip() for t in tags if str(t).strip()]
    # Ensure 5-8 tags
    defaults = [
        "shorts",
        channel_name.replace(" ", "").lower(),
        "highlights",
        "clips",
        "viral",
        "funny",
        "gaming",
        "livestream",
    ]
    for d in defaults:
        if len(tags) >= 8:
            break
        if d.lower() not in {t.lower() for t in tags}:
            tags.append(d)
    tags = tags[:8]
    if len(tags) < 5:
        tags.extend(defaults[len(tags) : 5])

    return {
        "title": title[:100],
        "description": description,
        "tags": tags[:8],
    }
