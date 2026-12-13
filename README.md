# Speed Clipper

Local engagement Shorts engine for **IShowSpeed** and **Ducky Bhai** (written permission). Every description includes a credit line.

Supports English + **Hindi/Hinglish**, emotion/moment typing, **LIVE** near-real-time clipping, and **risk flags** (swearing, double meaning, violence, sensitive).

`DRY_RUN=true` by default. You only **approve/reject** in the review queue.

## Quick start

```powershell
cd D:\speed-clipper
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Optional better picks:
# notepad .env  →  OPENAI_API_KEY=...   or   GEMINI_API_KEY=...
# Optional local LLM: ollama pull qwen2.5:7b
# Optional emotion NN: pip install torch torchaudio transformers

python tests\test_hinglish_emotion_risk.py
python tests\test_live_helpers.py
python tests\test_stage_signals.py

# VOD dry-run (one channel)
python run_pipeline.py --stages capture,clip --channel duckybhai --max-videos 1 --dry-run
python run_pipeline.py --stages capture,clip --channel ishowspeed --max-videos 1 --dry-run

# Review (shows risk flags + monetization warning)
python review_clips.py

# LIVE mode (rolling 2-min chunks → output/review + desktop notify)
python run_live.py --channel duckybhai --minutes 30
python run_live.py --channel ishowspeed --minutes 30
```

**Logs:** `logs/speedclip_YYYYMMDD.log` / `logs/speedclip_live_*.log`  
**Outputs:** `output/pending` → `output/review` → `output/approved|rejected` → `output/uploaded`

## Switch channels

In `config.yaml`, each channel has:

| Field | Meaning |
|---|---|
| `enabled` | include in pipeline |
| `language` | Whisper hint (`en`, `hi`, or auto) |
| `caption_script` | `latin` / `roman_hinglish` / `devanagari` |
| `scoring_weights` | boost anger/funny/swearing/etc. (Ducky has higher anger+swearing) |
| `live_url` | used by LIVE mode |
| `credit_line` | always appended to descriptions |

```powershell
python run_pipeline.py --channel duckybhai --stages clip --dry-run
python run_live.py --channel duckybhai
```

## LIVE mode

1. Ensure the channel is actually live (or point `live_url` at a test stream).
2. Install recorder: `pip install streamlink` (preferred) or use yt-dlp fallback.
3. Run `python run_live.py --channel <id> --minutes 30`.
4. Chunks land in `data/live/<channel>/<timestamp>/chunks/`.
5. High-scoring moments wait 30–60s, then cut with context → `output/review`.
6. Desktop notification fires per new clip; overlapping duplicates are skipped.
7. If processing lags (>2 chunks behind), Whisper drops to `signals.whisper_model_light` (`base`).

## Risk flags & bleep

Review UI shows: **strong language**, **adult double meaning**, **violence/smashing**, **sensitive/emotional**, plus a platform warning about age-restriction / demonetization.

Optional auto-mute swears:

```yaml
edit:
  bleep_swearing: true
```

## LLM

`llm.provider: auto` → OpenAI/Gemini if key in `.env`, else Ollama (`qwen2.5:7b` by default). Each run prints estimated USD cost.

Whisper default on this laptop is `small` (CPU). Raise to `large-v3` in `config.yaml` if you add a CUDA GPU.

## Local e2e (no YouTube / no LLM)

```powershell
python tests\test_edit_and_signals_e2e.py
python tests\test_learning.py
```

## Other clippers (OpenShorts · AutoClip · OpusClip)

See **`docs/CLIPPING_TOOLS.md`**. Quick launchers:

```powershell
.\scripts\setup_autoclip.ps1      # local UI → http://localhost:8000
.\scripts\setup_openshorts.ps1    # Docker dashboard → http://localhost:5175 (needs Gemini key)
.\scripts\open_opusclip.ps1       # cloud SaaS → https://clip.opus.pro
```

Vendors live under `vendor\autoclip` and `vendor\openshorts`.

## Manual input still needed

1. **LLM:** cloud key in `.env` (`OPENAI_API_KEY` or `GEMINI_API_KEY`) **or** install [Ollama](https://ollama.com/download) + `ollama pull qwen2.5:7b` (or `llama3.1:8b`)
2. **YouTube OAuth:** `credentials/client_secret.json` — see `docs/YOUTUBE_OAUTH.md`
3. Confirm IShowSpeed / Ducky Bhai URLs if handles differ; set `duckybhai.enabled: true` when ready
4. Always run `python review_clips.py` before upload (approve/reject only)
5. Optional face model: `python scripts\fetch_face_model.py`
6. Optional: `pip install torch torchaudio transformers` for wav2vec2 emotion (heuristic works without)
7. Optional LIVE: `pip install streamlink plyer`
8. **OpenShorts:** Gemini API key in dashboard Settings (+ Docker Desktop running)
9. **OpusClip:** account at https://clip.opus.pro
