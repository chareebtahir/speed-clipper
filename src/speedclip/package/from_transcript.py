"""Build a unique YouTube title, description, and tags from one clip's transcript.

The packaging model often fails and every clip then inherits the same hook
("BHAI DEKHO YE") and the same "Best moment from ..." description. This uses
the words actually spoken in that clip instead.
"""
from __future__ import annotations

import re
from typing import Any

_STAMP = re.compile(r"^\[\d+(?:\.\d+)?s\]\s*")
_SLUR = re.compile(
    r"\b(?:niggas?|niggers?|fucking|fucked|fucks|fuck|shit|bitch|motherfucker)\b",
    re.I,
)
_STOP = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with", "at",
    "is", "it", "this", "that", "you", "we", "i", "he", "she", "they", "my",
    "your", "me", "was", "are", "be", "do", "just", "so", "oh", "im", "i'm",
    "what", "have", "from", "like", "about", "there", "here", "all", "not",
    "but", "his", "her", "our", "got", "get", "gonna", "wanna",
    "dont", "don't", "its", "it's", "yeah", "okay", "alright", "very", "much",
    "them", "then", "than", "when", "into", "your", "yours",
    "only", "some", "more", "want", "whats", "lets", "going", "come", "back",
    "really", "thing", "things", "know", "think", "right", "good", "well",
    "speed", "bro", "man", "guys", "dude", "hold", "taking", "longer", "easy",
    "return", "stars", "baby", "feeling",  # weak as standalone title tags
}


def spoken_lines(excerpt: str) -> list[str]:
    lines: list[str] = []
    for raw in (excerpt or "").splitlines():
        text = _STAMP.sub("", raw).strip(" .|")
        text = re.sub(r"\s+", " ", text)
        letters = re.findall(r"[A-Za-z]", text)
        if len(letters) < 8:
            continue
        odd = sum(1 for ch in text if ord(ch) > 127)
        if odd / max(len(text), 1) > 0.2:
            continue
        lines.append(text)
    return lines


def _clean(text: str) -> str:
    text = _SLUR.sub("", text)
    text = re.sub(r"\b(what|who|where|how)\s+the\s+(was|is)\b", r"\1 \2", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" .,!|-")
    return text


def _score(line: str) -> int:
    words = line.split()
    score = 0
    if 4 <= len(words) <= 14:
        score += 4
    elif 3 <= len(words) <= 18:
        score += 2
    if "?" in line:
        score += 5
    if "!" in line:
        score += 2
    low = line.lower()
    for needle in ("what ", "wait", "look ", "no ", "god", "come on", "behind", "can't", "why ", "bro"):
        if needle in low:
            score += 2
    return score


def _as_title(line: str) -> str:
    text = _clean(line)
    if not text:
        return ""
    if "?" in line and not text.endswith("?"):
        text += "?"
    text = text[0].upper() + text[1:]
    words = text.split()
    if len(words) > 12:
        text = " ".join(words[:12])
        if "?" in line:
            text = text.rstrip("?") + "?"
    if len(text) > 70:
        text = text[:67].rsplit(" ", 1)[0]
    return text.strip()


def _best_lines(lines: list[str]) -> list[str]:
    return sorted(lines, key=_score, reverse=True)


def _title_from(lines: list[str]) -> str:
    ranked = _best_lines(lines)
    primary = _as_title(ranked[0])
    if len(primary.split()) >= 4:
        return primary
    for extra in ranked[1:4]:
        bit = _as_title(extra)
        if bit and bit.lower() not in primary.lower():
            joined = f"{primary} — {bit}".strip(" —")
            return joined[:70]
    return primary


def _keywords(lines: list[str], limit: int = 5) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for line in lines:
        for word in re.findall(r"[A-Za-z][A-Za-z']{3,}", _clean(line)):
            key = word.lower().replace("'", "")
            if key in _STOP or key in seen:
                continue
            seen.add(key)
            found.append(word[:20])
            if len(found) >= limit:
                return found
    return found


def _unique(title: str, used: dict[str, int]) -> str:
    """Keep trailing #hashtags when adding a uniqueness suffix."""
    base = title or "Watch this moment"
    count = used.get(base.lower(), 0)
    used[base.lower()] = count + 1
    if count == 0:
        return base[:100]
    suffix = f" ({count + 1})"
    # Prefer trimming the spoken hook, not the hashtag tail.
    parts = base.rsplit(" #", 1)
    if len(parts) == 2 and parts[1].strip():
        hook, hash_tail = parts[0], "#" + parts[1]
        room = 100 - len(suffix) - 1 - len(hash_tail)
        if room >= 12:
            hook = hook[:room].rsplit(" ", 1)[0].rstrip(" -—:")
            return f"{hook} {hash_tail}{suffix}".strip()[:100]
    return (base[: 100 - len(suffix)] + suffix).strip()


def _title_emoji(who: str, moment: str, line: str) -> str:
    """Pick one emoji that fits the creator / moment for Shorts titles."""
    low = f"{moment} {line}".lower()
    if "ducky" in who.lower():
        return "😂"
    if any(k in low for k in ("scream", "shout", "crazy", "insane", "wtf", "what")):
        return "😱"
    if any(k in low for k in ("laugh", "funny", "joke", "haha")):
        return "😂"
    if any(k in low for k in ("gta", "game", "mission", "crash", "fail")):
        return "🔥"
    if "?" in line:
        return "😳"
    return "🔥"


def _as_hashtag(word: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "", word or "")
    if len(clean) < 4:
        return ""
    if clean.lower() in _STOP:
        return ""
    return f"#{clean[0].upper()}{clean[1:24]}"


def _title_hashtags(who: str, channel: str, keywords: list[str] | None = None) -> list[str]:
    """Hashtags in the title: required Shorts/creator/Viral + keyword tags from speech."""
    tags = ["#Shorts"]
    if "ducky" in channel.lower():
        tags.append("#DuckyBhai")
    elif "speed" in channel.lower():
        tags.append("#IShowSpeed")
    elif "beast" in channel.lower():
        tags.append("#MrBeast")
    elif "cenat" in channel.lower() or "kai" in who.lower():
        tags.append("#KaiCenat")
    else:
        tags.append("#Reaction")
    tags.append("#Viral")
    seen = {t.lower() for t in tags}
    for word in keywords or []:
        tag = _as_hashtag(word)
        if not tag or tag.lower() in seen:
            continue
        tags.append(tag)
        seen.add(tag.lower())
        if len(tags) >= 5:  # 3 required + up to 2 strong keyword tags
            break
    return tags


def _with_emoji_and_hashtags(
    core: str,
    who: str,
    channel: str,
    moment: str,
    spoken: str,
    keywords: list[str] | None = None,
) -> str:
    """Build final title: emoji + hook + #hashtags, max 100 chars."""
    emoji = _title_emoji(who, moment, spoken)
    hashes = _title_hashtags(who, channel, keywords)
    prefix = f"{emoji} "
    body = (core or "Watch this moment").strip()

    def fit(hash_list: list[str]) -> str:
        hash_text = " ".join(hash_list)
        budget = 100 - len(prefix) - 1 - len(hash_text)
        if budget < 16:
            return ""
        chunk = body
        if len(chunk) > budget:
            chunk = chunk[:budget].rsplit(" ", 1)[0].rstrip(" -—:")
        if len(chunk) < 8:
            return ""
        return f"{prefix}{chunk} {hash_text}".strip()[:100]

    # Prefer full set; drop keyword tags first, then #Viral, keep #Shorts + creator.
    for n in range(len(hashes), 1, -1):
        title = fit(hashes[:n])
        if title and "#Shorts" in title:
            return title
    # Last resort: emoji + short body + #Shorts only
    return fit(["#Shorts"]) or f"{prefix}{body[:70]} #Shorts".strip()[:100]


def pack_from_transcript(meta: dict[str, Any], used_titles: dict[str, int] | None = None) -> dict[str, Any]:
    """Return youtube title, description, and tags that belong to this clip only."""
    lines = spoken_lines(str(meta.get("transcript_excerpt") or ""))
    channel = str(meta.get("channel_name") or "SPLITPEAK")
    credit = str(meta.get("credit_line") or f"Clipped from {channel}.")
    source = str(meta.get("source_url") or "")
    moment = str(meta.get("moment_type") or "reaction").replace("_", " ")
    ranked = _best_lines(lines)
    title = _title_from(lines) if lines else ""
    if not title:
        title = f"{channel} {moment} moment"
    who = "Ducky" if "ducky" in channel.lower() else "Speed" if "speed" in channel.lower() else channel.split()[0]
    if not title.lower().startswith(who.lower()):
        title = f"{who}: {title}"
    spoken_hint = ranked[0] if ranked else title
    keywords = _keywords(ranked[:3] or lines)
    title = _with_emoji_and_hashtags(title, who, channel, moment, spoken_hint, keywords)
    if used_titles is not None:
        title = _unique(title, used_titles)

    creator_tag = re.sub(r"[^A-Za-z0-9]", "", channel) or "Shorts"
    tags = [creator_tag, "Shorts", f"{who} reaction", "reaction Shorts", "viral Shorts", "split screen"]
    if "ducky" in channel.lower():
        tags.extend(["Ducky Bhai", "DuckyBhai Shorts"])
    elif "speed" in channel.lower():
        tags.extend(["IShowSpeed", "IShowSpeed Shorts", "Speed reacts"])
    for word in keywords:
        if word.lower() not in {t.lower() for t in tags}:
            tags.append(word)
    # YouTube accepts more than 8 tags; keep searchable ones first.
    tags = tags[:12]

    shown = []
    for line in (ranked[:2] if ranked else lines[:2]):
        bit = _clean(line)
        if bit and bit not in shown:
            shown.append(bit)
    quote = " ".join(shown)
    if not quote:
        quote = title
    hashtags = " ".join(
        f"#{re.sub(r'[^A-Za-z0-9]', '', tag)}"
        for tag in tags
        if tag and re.sub(r"[^A-Za-z0-9]", "", tag)
    )
    description = (
        f"{title}\n\n"
        f"{who} says it on camera: {quote}\n\n"
        f"Clean split Short: source on top, reaction underneath.\n"
        f"{credit}\n"
        f"Source: {source}\n\n"
        f"{hashtags}"
    ).strip()
    return {
        "title": title[:100],
        "description": description[:4900],
        "tags": tags,
        "quote": quote,
    }
