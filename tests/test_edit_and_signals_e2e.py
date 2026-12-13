"""Local e2e: sample video → signals → FakeLLM rank → render → review (no Ollama/YouTube)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from speedclip.edit.render import render_clip
from speedclip.package.metadata import generate_packaging
from speedclip.review.queue import decide, enqueue_for_review, list_pending
from speedclip.signals.audio_energy import analyze_audio_energy
from speedclip.signals.chat import analyze_chat
from speedclip.signals.combine import score_windows, select_candidates
from speedclip.signals.visual import analyze_visual


class FakeLLM:
    def complete_json(self, prompt: str, system: str | None = None):
        if "Create packaging" in prompt or "title options" in prompt.lower():
            return {
                "title_options": ["SPEED LOSES IT", "Chat goes crazy", "Insane reaction"],
                "description": (
                    "Wild moment from the stream.\n\n"
                    "Clipped from IShowSpeed — used with written permission.\n"
                    "Source: https://youtube.com/watch?v=sample_local"
                ),
                "tags": ["ishowspeed", "shorts", "highlight", "reaction", "viral"],
                "platforms": {
                    "youtube_shorts": {
                        "title": "SPEED LOSES IT",
                        "description": (
                            "Wild moment.\n\n"
                            "Clipped from IShowSpeed — used with written permission.\n"
                            "Source: https://youtube.com/watch?v=sample_local"
                        ),
                        "tags": ["ishowspeed", "shorts"],
                    },
                    "instagram": {"caption": "Insane", "hashtags": ["speed"]},
                    "tiktok": {"caption": "Insane", "hashtags": ["speed"]},
                    "facebook": {"caption": "Insane", "hashtags": ["speed"]},
                },
            }
        return {
            "clips": [
                {
                    "id": 0,
                    "start_time": 5.0,
                    "end_time": 28.0,
                    "score": 92,
                    "pick_reason": "audio peak + excited speech",
                    "hook_on_screen": "SPEED LOSES IT",
                },
                {
                    "id": 1,
                    "start_time": 18.0,
                    "end_time": 42.0,
                    "score": 84,
                    "pick_reason": "chat spike window",
                    "hook_on_screen": "CHAT GOES NUTS",
                },
            ]
        }

    def cost_summary(self):
        return {"provider": "fake", "model": "fake", "calls": 2, "estimated_usd": 0.0}


def _make_sample(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 1000:
        return
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
        "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=44100",
        "-filter_complex", "[1:a][2:a]amix=inputs=2:duration=first,volume=2",
        "-t", "45",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest",
        str(path),
    ]
    subprocess.run(cmd, check=True)


def _fake_transcript(duration: float = 45.0) -> dict:
    # Word-level fake transcript with some fillers to exercise trim
    words_script = [
        (0.5, "um"), (0.9, "so"), (1.3, "bro"), (1.7, "no"), (2.1, "way"),
        (2.6, "that"), (3.0, "is"), (3.4, "crazy"), (4.0, "look"), (4.4, "at"),
        (4.8, "this"), (8.0, "oh"), (8.3, "my"), (8.6, "god"), (12.0, "chat"),
        (12.4, "is"), (12.7, "losing"), (13.2, "it"), (20.0, "yeah"), (20.5, "okay"),
        (25.0, "insane"), (25.5, "reaction"), (30.0, "what"), (30.4, "just"),
        (30.8, "happened"), (35.0, "um"), (35.4, "anyway"), (40.0, "lets"),
        (40.4, "go"),
    ]
    words = []
    for t, w in words_script:
        words.append({"word": w, "start": t, "end": t + 0.35})
    # Group into segments
    segs = []
    chunk = []
    for w in words:
        chunk.append(w)
        if len(chunk) >= 5:
            segs.append(
                {
                    "start": chunk[0]["start"],
                    "end": chunk[-1]["end"],
                    "text": " ".join(x["word"] for x in chunk),
                    "words": chunk,
                }
            )
            chunk = []
    if chunk:
        segs.append(
            {
                "start": chunk[0]["start"],
                "end": chunk[-1]["end"],
                "text": " ".join(x["word"] for x in chunk),
                "words": chunk,
            }
        )
    return {"duration": duration, "segments": segs, "backend": "fake"}


def _fake_chat(path: Path) -> None:
    events = []
    for i, (t, text) in enumerate(
        [
            (8.1, "LMAO"),
            (8.2, "NO WAY"),
            (8.3, "😂😂😂"),
            (8.4, "BRO"),
            (12.5, "DEAD"),
            (12.6, "SCREAMING"),
            (25.2, "INSANE"),
            (30.5, "OH MY GOD"),
        ]
    ):
        events.append(
            {
                "replayChatItemAction": {
                    "videoOffsetTimeMsec": str(int(t * 1000)),
                    "actions": [
                        {
                            "addChatItemAction": {
                                "item": {
                                    "liveChatTextMessageRenderer": {
                                        "message": {"runs": [{"text": text}]}
                                    }
                                }
                            }
                        }
                    ],
                }
            }
        )
    path.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")


def main() -> int:
    sample = ROOT / "data" / "channels" / "ishowspeed" / "raw" / "sample_local" / "sample_local.mp4"
    chat = sample.with_name("sample_local.live_chat.json")
    _make_sample(sample)
    _fake_chat(chat)

    cfg = {
        "clipping": {
            "candidates_per_stream": 18,
            "keep_top": 2,
            "min_clip_seconds": 20,
            "max_clip_seconds": 60,
            "window_seconds": 20,
            "window_hop_seconds": 10,
        },
        "signals": {
            "transcript_weight": 0.30,
            "audio_energy_weight": 0.25,
            "chat_weight": 0.25,
            "visual_weight": 0.20,
            "use_yolo": False,
            "reaction_words": ["LMAO", "NO WAY", "BRO", "DEAD", "SCREAMING", "INSANE", "OH MY GOD"],
        },
        "edit": {
            "hook_words_min": 3,
            "hook_words_max": 6,
            "hook_display_seconds": 2.0,
            "gameplay_layout": "blur_bg",
            "loudnorm": True,
            "trim_filler": True,
        },
        "packaging": {
            "title_options": 3,
            "platforms": ["youtube_shorts", "instagram", "tiktok", "facebook"],
        },
    }

    transcript = _fake_transcript(45.0)

    print("1) audio…")
    audio = analyze_audio_energy(sample, window_seconds=20, hop_seconds=10)
    assert audio["windows"], "audio windows empty"

    print("2) chat…")
    chat_res = analyze_chat(chat, 45.0, 20, 10, cfg["signals"]["reaction_words"])
    assert chat_res["available"] and chat_res["windows"], "chat failed"

    print("3) visual…")
    vis = analyze_visual(sample, 45.0, 20, 10, use_yolo=False)
    assert vis["windows"], "visual windows empty"

    print("4) combine + LLM rank…")
    scored = score_windows(str(sample), transcript, str(chat), cfg)
    assert len(scored) >= 2
    llm = FakeLLM()
    cands = select_candidates(scored, llm, cfg)
    assert 1 <= len(cands) <= 2
    assert all(c.get("hook_on_screen") for c in cands)

    print("5) render + package…")
    out_root = ROOT / "output" / "pending" / "ishowspeed" / "sample_local"
    review_root = ROOT / "output" / "review"
    approved = ROOT / "output" / "approved"
    rejected = ROOT / "output" / "rejected"
    for d in (out_root, review_root, approved, rejected):
        d.mkdir(parents=True, exist_ok=True)

    rendered_paths = []
    for i, cand in enumerate(cands, 1):
        out_dir = out_root / f"clip_{i:02d}"
        result = render_clip(sample, cand, transcript, out_dir, cfg, clip_index=i)
        assert Path(result["clip_path"]).exists(), "clip missing"
        assert Path(result["thumb_path"]).exists(), "thumb missing"
        packaging = generate_packaging(
            result,
            llm,
            cfg,
            "IShowSpeed",
            "Clipped from IShowSpeed — used with written permission.",
            "https://youtube.com/watch?v=sample_local",
        )
        assert "written permission" in packaging["description"]
        meta = {
            **result,
            "clip_id": f"sample_local_{i:02d}",
            "channel_id": "ishowspeed",
            "packaging": packaging,
            "viral_score": result.get("viral_score", 90),
            "pick_reason": result.get("pick_reason"),
            "hook_on_screen": result.get("hook_on_screen"),
            "signal_scores": result.get("signal_scores"),
        }
        (out_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        enqueue_for_review(meta, review_root, "ishowspeed")
        rendered_paths.append(result["clip_path"])

    print("6) review approve/reject…")
    pending = list_pending(review_root)
    assert pending, "review queue empty"
    # Approve first, reject rest
    first = pending[0]
    decide(Path(first["_meta_path"]), "approve", title_index=0, approved_dir=approved, rejected_dir=rejected)
    for item in list_pending(review_root):
        decide(Path(item["_meta_path"]), "reject", approved_dir=approved, rejected_dir=rejected)

    approved_metas = list(approved.glob("*/*/meta.json"))
    assert approved_metas, "nothing approved"
    print("OK e2e — clips:", rendered_paths)
    print("Approved:", [str(p) for p in approved_metas])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
