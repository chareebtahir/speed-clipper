"""Dynamic phrase captions + on-screen hook (Shorts-safe ASS)."""
from __future__ import annotations

from pathlib import Path
from typing import Any


def write_ass(
    words: list[dict[str, Any]],
    out_path: Path,
    hook: str,
    hook_seconds: float = 2.0,
    clip_start: float = 0.0,
    clip_end: float = 60.0,
) -> Path:
    """Pro clipper captions: ALL CAPS, 1–3 words/line, one yellow word, mid-frame safe zone."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hook,Arial Black,84,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,7,3,8,80,80,180,1
Style: Cap,Arial Black,80,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,7,3,2,90,150,600,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    hook_clean = _plain(hook).upper()
    if hook_clean:
        lines.append(
            f"Dialogue: 1,{_ts(0)},{_ts(min(hook_seconds, 2.2))},Hook,,0,0,0,,{_plain(hook_clean)}"
        )

    local_words = _localize_words(words, clip_start, clip_end)
    phrases = _group_phrases(local_words, max_words=3)
    for phrase in phrases:
        text = _highlight_phrase(phrase["tokens"], phrase["active_idx"])
        lines.append(
            f"Dialogue: 0,{_ts(phrase['start'])},{_ts(phrase['end'])},Cap,,0,0,0,,{text}"
        )

    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def _localize_words(
    words: list[dict[str, Any]], clip_start: float, clip_end: float
) -> list[dict[str, Any]]:
    dur = max(0.1, clip_end - clip_start)
    out: list[dict[str, Any]] = []
    for w in words:
        ws = float(w["start"]) - clip_start
        we = float(w["end"]) - clip_start
        if we < 0 or ws > dur:
            continue
        token = _plain(str(w.get("word") or "")).upper()
        if not token:
            continue
        ws = max(0.0, ws)
        we = min(dur, max(ws + 0.08, we))
        out.append({"word": token, "start": ws, "end": we})
    return out


def _group_phrases(words: list[dict[str, Any]], max_words: int = 4) -> list[dict[str, Any]]:
    if not words:
        return []
    phrases: list[dict[str, Any]] = []
    i = 0
    while i < len(words):
        chunk = words[i : i + max_words]
        # Prefer ending a phrase on punctuation / pause
        cut = len(chunk)
        for j, w in enumerate(chunk):
            if any(w["word"].endswith(p) for p in ".!?,;:"):
                cut = j + 1
                break
            if j > 0 and (w["start"] - chunk[j - 1]["end"]) > 0.45:
                cut = j
                break
        chunk = chunk[: max(1, cut)]
        # show each line a beat before it is spoken so it never feels late
        start = max(0.0, chunk[0]["start"] - CAPTION_LEAD)
        end = max(chunk[-1]["end"], start + 0.35)
        # Hold until next phrase (small gap) so captions don't flicker
        next_start = (
            words[i + len(chunk)]["start"] - CAPTION_LEAD if i + len(chunk) < len(words) else end + 0.4
        )
        end = min(max(end, next_start - 0.04), start + 2.4)
        # Highlight the longest content word (usually the punch)
        active_idx = max(
            range(len(chunk)),
            key=lambda k: len(chunk[k]["word"].strip(".,!?;:'\"")) if chunk[k]["word"].lower() not in _SKIP else 0,
        )
        phrases.append(
            {
                "tokens": [w["word"] for w in chunk],
                "active_idx": active_idx,
                "start": start,
                "end": end,
            }
        )
        i += len(chunk)
    return phrases


CAPTION_LEAD = 0.1

_SKIP = {
    "a", "an", "the", "to", "of", "and", "or", "in", "on", "at", "for", "is", "are",
    "was", "were", "be", "i", "you", "he", "she", "it", "we", "they", "my", "your",
}


def _highlight_phrase(tokens: list[str], active_idx: int) -> str:
    parts: list[str] = []
    for i, tok in enumerate(tokens):
        safe = _plain(tok)
        if i == active_idx:
            # ASS override tags MUST keep curly braces — never escape them
            parts.append(r"{\c&H0000FFFF&\b1}" + safe + r"{\r}")
        else:
            parts.append(safe)
    return " ".join(parts)


def _plain(text: str) -> str:
    """Escape ASS special chars in user text only (not override tags)."""
    t = (text or "").replace("\n", " ").strip()
    # Strip any accidental override braces from model output
    t = t.replace("{", "").replace("}", "")
    return t.replace("\\", "")


def _ts(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
