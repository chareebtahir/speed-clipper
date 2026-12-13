# Setup status

## Verified

- Hindi/Hinglish channel config (Ducky Bhai `language: hi`, Roman Hinglish captions)
- Emotion heuristic + optional wav2vec2 path
- Audio events (smash/shout/laugh/silence)
- Text flags (EN + Hinglish lexicon + LLM)
- Risk flags in review UI + optional swear bleep
- LIVE helpers (recorder selection, dedupe)
- Unit tests: `tests/test_hinglish_emotion_risk.py`, `tests/test_live_helpers.py`

## Optional installs

```powershell
pip install streamlink plyer
pip install torch torchaudio transformers   # real emotion model
winget install Ollama.Ollama
ollama pull qwen2.5:7b
```
