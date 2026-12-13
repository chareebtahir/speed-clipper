"""Combine multi-signal scores, label moment types, LLM-rank top candidates."""
from __future__ import annotations

import logging
from typing import Any

from . import audio_energy, audio_events, chat, emotion, text_flags, transcript as transcript_mod, visual

log = logging.getLogger("speedclip.signals.combine")


def score_windows(
    video_path: str,
    transcript: dict[str, Any],
    chat_path: str | None,
    cfg: dict[str, Any],
    channel: dict[str, Any] | None = None,
    llm=None,
) -> list[dict[str, Any]]:
    channel = channel or {}
    clip_cfg = cfg.get("clipping") or {}
    sig = cfg.get("signals") or {}
    window = float(clip_cfg.get("window_seconds", 45))
    hop = float(clip_cfg.get("window_hop_seconds", 15))
    duration = float(transcript.get("duration") or 0.0)

    audio = audio_energy.analyze_audio_energy(video_path, window, hop)
    if duration <= 0:
        duration = float(audio.get("duration") or 0.0)

    events = audio_events.analyze_audio_events(video_path, duration, window, hop)
    emo = emotion.analyze_emotion(video_path, duration, window, hop, cfg)
    chat_res = chat.analyze_chat(
        chat_path,
        duration,
        window,
        hop,
        reaction_words=list(sig.get("reaction_words") or []),
    )
    vis = visual.analyze_visual(
        video_path,
        duration,
        window,
        hop,
        use_yolo=bool(sig.get("use_yolo", False)),
    )

    tw: list[dict[str, Any]] = []
    t = 0.0
    while t < duration:
        w_end = min(t + window, duration)
        segs = [
            s for s in transcript.get("segments", [])
            if not (s["end"] < t or s["start"] > w_end)
        ]
        text = " ".join(s.get("text", "") for s in segs)
        dens = len(text.split()) / max(1.0, w_end - t)
        bangs = text.count("!") + text.upper().count("WHAT") + text.upper().count("NO ")
        # Hindi/Hinglish excitement particles
        hi_hits = sum(1 for tok in ("kya", "yaar", "bhai", "oyee", "pagal", "mazak") if tok in text.lower())
        tw.append({"start": t, "end": w_end, "density": dens, "bangs": bangs + hi_hits, "text_len": len(text)})
        t += hop

    dens_max = max((x["density"] for x in tw), default=1.0) or 1.0
    bang_max = max((x["bangs"] for x in tw), default=1.0) or 1.0
    for x in tw:
        x["score"] = 0.6 * (x["density"] / dens_max) + 0.4 * (x["bangs"] / bang_max)

    wt_t = float(sig.get("transcript_weight", 0.22))
    wt_a = float(sig.get("audio_energy_weight", 0.18))
    wt_e = float(sig.get("emotion_weight", 0.20))
    wt_c = float(sig.get("chat_weight", 0.20))
    wt_v = float(sig.get("visual_weight", 0.12))
    wt_f = float(sig.get("text_flag_weight", 0.08))
    if not chat_res.get("available"):
        total = wt_t + wt_a + wt_e + wt_v + wt_f
        wt_t, wt_a, wt_e, wt_v, wt_f, wt_c = (
            wt_t / total, wt_a / total, wt_e / total, wt_v / total, wt_f / total, 0.0
        )

    audio_map = {(round(w["start"], 2), round(w["end"], 2)): w for w in audio.get("windows", [])}
    event_map = {(round(w["start"], 2), round(w["end"], 2)): w for w in events.get("windows", [])}
    emo_map = {(round(w["start"], 2), round(w["end"], 2)): w for w in emo.get("windows", [])}
    chat_map = {(round(w["start"], 2), round(w["end"], 2)): w for w in chat_res.get("windows", [])}
    vis_map = {(round(w["start"], 2), round(w["end"], 2)): w for w in vis.get("windows", [])}

    ch_weights = channel.get("scoring_weights") or {}

    curve = audio.get("curve") or []
    step = float(audio.get("curve_step") or 0.5)
    segments = transcript.get("segments") or []
    pro_cut = bool(clip_cfg.get("pro_cut", True)) and bool(curve)
    cut_cfg = {
        "lead": float(clip_cfg.get("hook_lead_seconds", 1.5)),
        "min": float(clip_cfg.get("min_clip_seconds", 15)),
        "target": float(clip_cfg.get("target_clip_seconds", 28)),
        "max": float(clip_cfg.get("max_clip_seconds", 40)),
        "median_level": float(sorted(curve)[len(curve) // 2]) if curve else 0.0,
    }

    combined: list[dict[str, Any]] = []
    for x in tw:
        key = (round(x["start"], 2), round(x["end"], 2))
        a = audio_map.get(key, {})
        ev = event_map.get(key, {})
        em = emo_map.get(key, {})
        c = chat_map.get(key, {})
        v = vis_map.get(key, {})
        excerpt = transcript_mod.transcript_text_for_window(transcript, x["start"], x["end"])[:1200]
        lex = text_flags.flag_window_lexicon(excerpt)

        audio_blend = 0.6 * float(a.get("score", 0)) + 0.4 * float(ev.get("score", 0))
        emo_score = float(em.get("score", 0))
        flag_score = float(lex.get("lexicon_score", 0))

        base_score = (
            wt_t * float(x.get("score", 0))
            + wt_a * audio_blend
            + wt_e * emo_score
            + wt_c * float(c.get("score", 0))
            + wt_v * float(v.get("score", 0))
            + wt_f * flag_score
        )

        moment_type = _label_moment(em, ev, lex, c)
        # Channel-specific boost (e.g. Ducky anger/swearing)
        boost = float(ch_weights.get(moment_type, 0)) * 0.15
        if moment_type == "angry":
            boost += float(ch_weights.get("anger", 0)) * 0.1
        if lex.get("strong_language"):
            boost += float(ch_weights.get("swearing", 0)) * 0.2
        # Prefer creator reaction speech; demote documentary VO / polished narration
        boost += _reaction_boost(excerpt)
        boost -= _narration_penalty(excerpt)
        try:
            from ..learn.local_bias import moment_bias
            from ..config import project_root

            boost += moment_bias(project_root(), moment_type)
        except Exception:
            pass
        score = min(1.0, max(0.0, base_score + boost))

        peak_candidates = [a.get("peak_time"), ev.get("peak_time"), c.get("peak_time"), v.get("peak_time")]
        peak_candidates = [p for p in peak_candidates if isinstance(p, (int, float))]
        if pro_cut and peak_candidates:
            peak = _loudest_peak(curve, step, peak_candidates)
            suggested_start, payoff_end = _pro_cut(curve, step, segments, peak, duration, cut_cfg)
        else:
            suggested_start = float(min(peak_candidates)) if peak_candidates else float(x["start"])
            suggested_start = max(float(x["start"]), suggested_start - 0.3)
            payoff_end = None

        reasons = []
        if audio_blend > 0.55:
            reasons.append("loud/excited audio")
        if float(ev.get("score", 0)) > 0.4:
            tags = [k for k in ("smash", "shout", "laugh", "sudden_silence") if ev.get(k)]
            reasons.append("audio events: " + ",".join(tags or ["peak"]))
        if emo_score > 0.45:
            reasons.append(f"emotion={em.get('emotion_label')}")
        if float(c.get("score", 0)) > 0.55:
            reasons.append("chat spike")
        if float(v.get("score", 0)) > 0.55:
            reasons.append("motion/scene change")
        if lex.get("strong_language") or lex.get("strong_reaction"):
            reasons.append("text reaction/swearing")
        if not reasons:
            reasons.append("combined multi-signal interest")

        combined.append(
            {
                "start": float(x["start"]),
                "end": float(x["end"]),
                "suggested_start": suggested_start,
                "payoff_end": payoff_end,
                "score": float(score),
                "moment_type": moment_type,
                "signal_scores": {
                    "transcript": float(x.get("score", 0)),
                    "audio": audio_blend,
                    "emotion": emo_score,
                    "chat": float(c.get("score", 0)),
                    "visual": float(v.get("score", 0)),
                    "text_flags": flag_score,
                },
                "audio_events": {
                    "smash": bool(ev.get("smash")),
                    "shout": bool(ev.get("shout")),
                    "laugh": bool(ev.get("laugh")),
                    "sudden_silence": bool(ev.get("sudden_silence")),
                },
                "emotion": {
                    "label": em.get("emotion_label"),
                    "confidence": em.get("emotion_confidence"),
                },
                "reason": ", ".join(reasons),
                "transcript_excerpt": excerpt,
            }
        )

    combined.sort(key=lambda w: w["score"], reverse=True)

    if llm is not None:
        combined = text_flags.flag_windows_with_llm(combined, llm, channel=channel)
        for w in combined:
            rf = w.setdefault("risk_flags", {})
            # Tennis ball hits ≠ violence — require smash + shout/reaction
            rf["violence_smashing"] = _is_violence(w)
            if (w.get("emotion") or {}).get("label") in {"emotional", "anxiety"}:
                rf["sensitive_emotional"] = True
            mt = (w.get("text_flags") or {}).get("moment_type")
            if mt and mt not in {"unknown", "hype"}:
                w["moment_type"] = mt
            elif mt == "hype":
                w["moment_type"] = "excitement"
    else:
        for w in combined:
            lex = text_flags.flag_window_lexicon(w.get("transcript_excerpt") or "")
            violence = _is_violence({**w, "text_flags": lex})
            w["text_flags"] = {
                "strong_language": lex["strong_language"],
                "adult_double_meaning": False,
                "sensitive_emotional": w["moment_type"] == "emotional",
                "strong_reaction": lex["strong_reaction"],
                "violence_smashing": violence,
                "confidence": lex["lexicon_score"],
                "reason": "lexicon/heuristic",
                "moment_type": w["moment_type"],
            }
            w["risk_flags"] = text_flags._to_risk(w["text_flags"])

    combined.sort(key=lambda w: w["score"], reverse=True)
    return combined


def select_candidates(
    scored: list[dict[str, Any]],
    llm,
    cfg: dict[str, Any],
    channel: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Take top N windows, ask bilingual LLM to refine/rank into keep_top clips."""
    channel = channel or {}
    clip_cfg = cfg.get("clipping") or {}
    n_cand = int(clip_cfg.get("candidates_per_stream", 18))
    keep = int(clip_cfg.get("keep_top", 10))
    min_s = float(clip_cfg.get("min_clip_seconds", 20))
    max_s = float(clip_cfg.get("max_clip_seconds", 60))
    caption_script = channel.get("caption_script") or (cfg.get("edit") or {}).get("caption_script_default", "roman_hinglish")

    pool: list[dict[str, Any]] = []
    for w in scored:
        if len(pool) >= n_cand:
            break
        if any(_overlap(w, p) > 0.4 for p in pool):
            continue
        pool.append(w)

    brief = []
    for i, w in enumerate(pool):
        brief.append(
            {
                "id": i,
                "start": w["suggested_start"],
                "end": w["end"],
                "score": round(w["score"], 3),
                "moment_type": w.get("moment_type"),
                "reason": w["reason"],
                "risk_flags": w.get("risk_flags"),
                "transcript": w["transcript_excerpt"][:600],
            }
        )

    lang = channel.get("language") or "auto"
    hook_lang = _hook_language(channel)
    hook_example = "HE NEVER PLAYED TENNIS" if hook_lang == "en" else "BHAI PAGAL HO GAYA"
    system = (
        "You are an elite short-form editor for viral YouTube Shorts / Reels / TikTok. "
        "You clip IShowSpeed and Ducky Bhai. Prefer creator reactions, fails, rage, laughs, "
        "and self-contained punchlines. Reject polished documentary narration and ads. "
        "No fake claims. JSON only."
    )
    prompt = f"""Channel: {channel.get('name', 'unknown')} | language: {lang} | hook language: {hook_lang}

Pick EXACTLY {keep} distinct clips (or as many as possible if fewer are good).

Hard rules:
- Duration {min_s}-{max_s}s, start on the tension/surprise (not VO setup)
- REJECT documentary voiceover, sponsor reads, credits, and calm talking-head intros
- Prefer first-person creator speech, screams, fails, arguments, punchlines
- hook_on_screen: 3-6 words in {hook_lang} ONLY (example: "{hook_example}")
- moment_type: angry|funny|emotional|shocking|excitement
- Clips must not heavily overlap

Candidates:
{brief}

Respond ONLY:
{{"clips":[{{"id":0,"start_time":0.0,"end_time":30.0,"score":90,"pick_reason":"...","hook_on_screen":"{hook_example}","moment_type":"excitement"}}]}}
"""
    try:
        data = llm.complete_json(prompt, system=system)
        clips_raw = data.get("clips") or []
    except Exception as e:
        log.warning("LLM ranking failed (%s); using signal scores only", e)
        clips_raw = []

    if len(clips_raw) < keep:
        log.warning("LLM returned %d/%d clips — padding from signal scores", len(clips_raw), keep)
        used_ids = {int(c.get("id", -1)) for c in clips_raw}
        for i, w in enumerate(pool):
            if len(clips_raw) >= keep:
                break
            if i in used_ids:
                continue
            if _narration_penalty(w.get("transcript_excerpt") or "") >= 0.12:
                continue
            if w.get("payoff_end"):
                end = float(w["payoff_end"])
            else:
                end = min(float(w["suggested_start"]) + min(max_s, 35), float(w["end"]))
            if end - float(w["suggested_start"]) < min_s:
                end = float(w["suggested_start"]) + min_s
            clips_raw.append(
                {
                    "id": i,
                    "start_time": w["suggested_start"],
                    "end_time": end,
                    "score": int(float(w["score"]) * 100),
                    "pick_reason": w.get("reason"),
                    "hook_on_screen": _default_hook(w, hook_lang),
                    "moment_type": w.get("moment_type", "shocking"),
                }
            )

    out: list[dict[str, Any]] = []
    used_ranges: list[tuple[float, float]] = []
    for c in clips_raw:
        if len(out) >= keep:
            break
        idx = int(c.get("id", 0))
        base = pool[idx] if 0 <= idx < len(pool) else (pool[0] if pool else {})
        start = float(c.get("start_time", base.get("suggested_start", 0)))
        end = float(c.get("end_time", start + min_s))
        if end - start < min_s:
            end = start + min_s
        if end - start > max_s:
            end = start + max_s
        # Skip heavy overlaps
        if any(_overlap({"start": start, "end": end}, {"start": a, "end": b}) > 0.45 for a, b in used_ranges):
            continue
        hook = _normalize_hook(str(c.get("hook_on_screen") or _default_hook(base, hook_lang)), hook_lang, cfg)
        # Keep metadata aligned to the actual cut (not the original window)
        excerpt = transcript_mod.transcript_text_for_window(
            {"segments": [{"start": start, "end": end, "text": base.get("transcript_excerpt") or ""}]},
            start,
            end,
        )
        # Prefer regenerating excerpt when we have full transcript segments on the window
        raw_excerpt = base.get("transcript_excerpt") or ""
        if raw_excerpt and abs(float(base.get("start", start)) - start) < 1.0:
            excerpt = raw_excerpt
        elif raw_excerpt and "[" in raw_excerpt:
            # Filter lines whose timestamps fall inside the cut
            kept = []
            for line in raw_excerpt.split("\n"):
                try:
                    ts = float(line.split("s]")[0].lstrip("["))
                except Exception:
                    kept.append(line)
                    continue
                if start - 1.0 <= ts <= end + 1.0:
                    kept.append(line)
            if kept:
                excerpt = "\n".join(kept)
        out.append(
            {
                **base,
                "start_time": start,
                "end_time": end,
                "start": start,
                "end": end,
                "transcript_excerpt": excerpt or raw_excerpt,
                "viral_score": int(c.get("score", int(float(base.get("score", 0)) * 100))),
                "pick_reason": c.get("pick_reason") or base.get("reason"),
                "hook_on_screen": hook,
                "moment_type": c.get("moment_type") or base.get("moment_type"),
                "caption_script": caption_script,
            }
        )
        used_ranges.append((start, end))
    out.sort(key=lambda x: x.get("viral_score", 0), reverse=True)
    log.info("Selected %d candidates from %d scored windows", len(out), len(scored))
    return out


def _loudest_peak(curve: list[float], step: float, peaks: list[float]) -> float:
    """Of the per-signal peak times, the one where the stream is actually loudest."""
    def level(t: float) -> float:
        i = int(t / step)
        return max(curve[max(0, i - 1): i + 2] or [0.0])

    return float(max(peaks, key=level))


def _pro_cut(
    curve: list[float],
    step: float,
    segments: list[dict[str, Any]],
    peak: float,
    duration: float,
    cut: dict[str, float],
) -> tuple[float, float]:
    """Pro clipper cut: open just before the reaction, end once it dies down.

    Start: ``lead`` seconds before the peak, snapped back to the sentence start if close.
    End: first 1.5 s lull after ``min`` seconds (quieter than both twice the video's median
    level and a quarter of the peak), else the sentence end nearest ``target``; never
    longer than ``max``.
    """
    start = max(0.0, peak - cut["lead"])
    for s in segments:
        if float(s["start"]) <= start <= float(s["end"]) and start - float(s["start"]) <= 1.5:
            start = float(s["start"])
            break

    i_peak = int(peak / step)
    peak_level = max(curve[max(0, i_peak - 1): i_peak + 3] or [0.0]) or 1e-6
    lull = max(2.0 * cut["median_level"], 0.25 * peak_level)
    quiet_needed = 1.5
    quiet = 0.0
    end = None
    t = start + cut["min"]
    limit = min(start + cut["max"], duration or start + cut["max"])
    while t < limit:
        i = int(t / step)
        if i >= len(curve):
            break
        quiet = quiet + step if curve[i] < lull else 0.0
        if quiet >= quiet_needed:
            end = t - quiet + 0.6
            break
        t += step

    if end is None:
        target = start + cut["target"]
        ends = [float(s["end"]) for s in segments if start + cut["min"] <= float(s["end"]) <= limit]
        end = min(ends, key=lambda e: abs(e - target)) + 0.3 if ends else target
    else:
        # don't chop a sentence that is still going
        for s in segments:
            if float(s["start"]) < end < float(s["end"]) and float(s["end"]) - end <= 2.0:
                end = float(s["end"]) + 0.3
                break
    end = max(start + cut["min"], min(end, limit))
    return round(start, 2), round(end, 2)


def _label_moment(em: dict, ev: dict, lex: dict, chat_w: dict) -> str:
    label = (em.get("emotion_label") or "neutral").lower()
    # Smash alone (ball hits) is NOT anger
    if label == "angry" or (lex.get("strong_language") and float(chat_w.get("score", 0)) > 0.35):
        return "angry"
    if ev.get("smash") and ev.get("shout") and float(chat_w.get("score", 0)) > 0.45:
        return "angry"
    if label in {"funny"} or (ev.get("laugh") and not ev.get("smash")):
        return "funny"
    if label in {"emotional", "anxiety"} or ev.get("sudden_silence"):
        return "emotional"
    if label in {"shocking"} or float(chat_w.get("score", 0)) > 0.7:
        return "shocking"
    if label in {"excitement"} or ev.get("shout"):
        return "excitement"
    return "shocking" if float(chat_w.get("score", 0)) > 0.5 else "funny"


def _is_violence(w: dict[str, Any]) -> bool:
    ev = w.get("audio_events") or {}
    tf = w.get("text_flags") or {}
    if not ev.get("smash"):
        return bool(tf.get("violence_smashing"))
    return bool(ev.get("shout") or tf.get("strong_reaction") or tf.get("strong_language"))


def _narration_penalty(text: str) -> float:
    t = (text or "").lower()
    cues = (
        "annals of history", "presented by", "grand slam", "career singles",
        "in the annals", "olympic", "embodied these", "sport of kings",
        "producers", "executive producer", "this is speed ghost",
    )
    hits = sum(1 for c in cues if c in t)
    # Third-person documentary cadence
    if "serena williams" in t and ("titles" in t or "greatest" in t):
        hits += 2
    return min(0.25, 0.06 * hits)


def _reaction_boost(text: str) -> float:
    t = (text or "").lower()
    cues = (
        "oh my god", "oh god", "no way", "let's go", "bro", "what the",
        "i never", "i can't", "hold on", "yes!", "oh yes", "are you kidding",
        "destroy", "nervous", "scared", "help", "missed", "come on",
    )
    hits = sum(1 for c in cues if c in t)
    bangs = t.count("!")
    return min(0.22, 0.04 * hits + 0.02 * min(bangs, 4))


def _hook_language(channel: dict[str, Any]) -> str:
    lang = (channel.get("language") or "en").lower()
    script = (channel.get("caption_script") or "").lower()
    if lang.startswith("hi") or script in {"roman_hinglish", "devanagari"}:
        return "roman_hinglish"
    return "en"


def _default_hook(w: dict[str, Any], hook_lang: str) -> str:
    excerpt = (w.get("transcript_excerpt") or "").replace("\n", " ")
    # Pull a punchy phrase from the transcript when possible
    for needle, hook in (
        ("oh my god", "OH MY GOD"),
        ("oh god", "OH GOD"),
        ("i never", "I NEVER"),
        ("no way", "NO WAY"),
        ("let's go", "LET'S GO"),
        ("hold my god", "HOLD ON"),
        ("serena", "VS SERENA"),
        ("nervous", "HE IS NERVOUS"),
        ("destroy", "SHE WILL DESTROY HIM"),
    ):
        if needle in excerpt.lower():
            return hook if hook_lang == "en" else {
                "OH MY GOD": "KYA BAAT HAI",
                "OH GOD": "HAYE ALLAH",
                "I NEVER": "PEHLI BAAR",
                "NO WAY": "YE KYA HO GAYA",
                "LET'S GO": "CHALO BHAI",
                "HOLD ON": "RUK JA BHAI",
                "VS SERENA": "SERENA VS BHAI",
                "HE IS NERVOUS": "BHAI DARR GAYA",
                "SHE WILL DESTROY HIM": "KHATAM HO GAYA",
            }.get(hook, "BHAI DEKHO YE")
    if hook_lang == "roman_hinglish":
        return "BHAI DEKHO YE"
    mt = (w.get("moment_type") or "").lower()
    return {
        "angry": "HE LOST IT",
        "funny": "THIS IS WILD",
        "emotional": "THIS HIT HARD",
        "shocking": "NO WAY",
        "excitement": "LET'S GO",
    }.get(mt, "WATCH THIS")


def _normalize_hook(hook: str, hook_lang: str, cfg: dict[str, Any]) -> str:
    h = " ".join((hook or "").upper().split())
    # Force English hooks for English channels (LLM often copies Hinglish examples)
    hinglish_markers = ("BHAI", "PAGAL", "KYA", "HAYE", "OYYE", "DEKHO", "YAAR")
    if hook_lang == "en" and any(m in h for m in hinglish_markers):
        h = "WATCH THIS"
    return _clamp_hook(h, cfg)


def _overlap(a: dict[str, Any], b: dict[str, Any]) -> float:
    a0, a1 = float(a["start"]), float(a["end"])
    b0, b1 = float(b["start"]), float(b["end"])
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    dur = max(1e-6, a1 - a0)
    return inter / dur


def _clamp_hook(hook: str, cfg: dict[str, Any]) -> str:
    edit = cfg.get("edit") or {}
    # Keep original casing for Hinglish hooks; just trim word count
    words = hook.strip().split()
    mn = int(edit.get("hook_words_min", 3))
    mx = int(edit.get("hook_words_max", 6))
    if len(words) < mn:
        words = (words + ["NO", "WAY", "BHAI"])[:mn]
    return " ".join(words[:mx])
