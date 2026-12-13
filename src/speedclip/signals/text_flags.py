"""LLM + lexicon flags for swearing, strong reactions, Hindi/Hinglish double meanings."""
from __future__ import annotations

import logging
import re
from typing import Any

log = logging.getLogger("speedclip.signals.text_flags")

# Lightweight lexicon (English + common Hinglish transliterations). Not exhaustive.
_SWEAR_RE = re.compile(
    r"\b("
    r"fuck|shit|bitch|asshole|bastard|"
    r"bc|mc|bhenchod|madarchod|chodu|chutiya|gandu|haramzada|saala|behenchod|"
    r"lund|lauda|randi"
    r")\b",
    re.IGNORECASE,
)

_REACTION_RE = re.compile(
    r"("
    r"no way|what the|oh my god|are you kidding|i can't|"
    r"kya baat|kya scene|pagal ho|mazak|sach mein|oye hoye|haye|bakchodi|"
    r"gaali|tohba|astaghfirullah"
    r")",
    re.IGNORECASE,
)


def flag_window_lexicon(text: str) -> dict[str, Any]:
    swears = _SWEAR_RE.findall(text or "")
    reactions = _REACTION_RE.findall(text or "")
    return {
        "strong_language": bool(swears),
        "strong_language_hits": list({s.lower() for s in swears}),
        "strong_reaction": bool(reactions),
        "lexicon_score": min(1.0, 0.35 * len(swears) + 0.25 * len(reactions)),
    }


def flag_windows_with_llm(
    windows: list[dict[str, Any]],
    llm,
    channel: dict[str, Any] | None = None,
    max_windows: int = 12,
) -> list[dict[str, Any]]:
    """Ask LLM to flag swearing / double meanings / strong reactions (bilingual)."""
    channel = channel or {}
    lang = channel.get("language") or "auto"
    brief = []
    for i, w in enumerate(windows[:max_windows]):
        brief.append(
            {
                "id": i,
                "text": (w.get("transcript_excerpt") or "")[:500],
                "start": w.get("start"),
                "end": w.get("end"),
            }
        )
    system = (
        "You are a bilingual content moderator for English + Hindi/Hinglish streaming clips. "
        "Understand Hindi slang, gaaliyan, jokes, and double-meaning (اشلیا/double meaning) wordplay. "
        "Be precise — do not invent claims. JSON only."
    )
    prompt = f"""Channel language hint: {lang}
For each window, flag:
- swearing (English or Hindi/Hinglish)
- strong_reaction (shock, rage, hype)
- adult_double_meaning (suggestive / double meaning lines)
- sensitive_emotional (crying, panic, distress)

Return confidence 0-1 and a short reason (English or Hinglish OK).

Windows:
{brief}

Respond ONLY:
{{"flags":[{{"id":0,"swearing":true,"strong_reaction":true,"adult_double_meaning":false,"sensitive_emotional":false,"confidence":0.8,"reason":"clear gaali + rage","moment_type":"angry"}}]}}
"""
    try:
        data = llm.complete_json(prompt, system=system)
        items = data.get("flags") or []
    except Exception as e:
        log.warning("LLM text flags failed (%s); lexicon only", e)
        items = []

    by_id = {int(x.get("id", -1)): x for x in items if isinstance(x, dict)}
    out = []
    for i, w in enumerate(windows):
        lex = flag_window_lexicon(w.get("transcript_excerpt") or "")
        llm_f = by_id.get(i, {}) if i < max_windows else {}
        flags = {
            "strong_language": bool(llm_f.get("swearing") or lex["strong_language"]),
            "adult_double_meaning": bool(llm_f.get("adult_double_meaning")),
            "sensitive_emotional": bool(llm_f.get("sensitive_emotional")),
            "strong_reaction": bool(llm_f.get("strong_reaction") or lex["strong_reaction"]),
            # Smash alone is often a ball/door hit — require shout or swear too
            "violence_smashing": bool(
                w.get("audio_events", {}).get("smash")
                and (
                    w.get("audio_events", {}).get("shout")
                    or lex["strong_language"]
                    or llm_f.get("strong_reaction")
                )
            ),
            "confidence": float(llm_f.get("confidence") or lex["lexicon_score"] or 0.0),
            "reason": str(llm_f.get("reason") or ("lexicon hit" if lex["strong_language"] else "")),
            "moment_type": str(llm_f.get("moment_type") or w.get("moment_type") or "unknown"),
            "lexicon_hits": lex.get("strong_language_hits") or [],
        }
        merged = {**w, "text_flags": flags, "risk_flags": _to_risk(flags)}
        out.append(merged)
    return out


def _to_risk(flags: dict[str, Any]) -> dict[str, bool]:
    return {
        "strong_language": bool(flags.get("strong_language")),
        "adult_double_meaning": bool(flags.get("adult_double_meaning")),
        "violence_smashing": bool(flags.get("violence_smashing")),
        "sensitive_emotional": bool(flags.get("sensitive_emotional")),
    }
