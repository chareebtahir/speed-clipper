# Clipping tools setup (OpenShorts · AutoClip · OpusClip)

Alongside **speed-clipper** (your custom IShowSpeed / Ducky Bhai pipeline), these three tools cover the OpusClip-style workflow.

| Tool | Type | Where | Cost |
|---|---|---|---|
| **speed-clipper** | Custom local pipeline | `D:\speed-clipper` | Free (Ollama) |
| **OpenShorts** | Open-source OpusClip alternative | `vendor\openshorts` (Docker) | Free self-host; needs Gemini key |
| **AutoClip** | Local-first desktop/web clipper | `vendor\autoclip` | Free; Ollama or cloud key |
| **OpusClip** | Hosted SaaS | [clip.opus.pro](https://clip.opus.pro) | Free tier + paid |

---

## 1. AutoClip (local)

```powershell
cd D:\speed-clipper\vendor\autoclip
.\.venv\Scripts\Activate.ps1
# Build UI once (needs Node 20+)
cd frontend; npm install; npm run build; cd ..
autoclip doctor
# Point at local Ollama (qwen2.5:7b already installed)
autoclip serve
```

Open **http://localhost:8000**

**CLI clip a file/URL:**
```powershell
autoclip clip "D:\speed-clipper\data\channels\ishowspeed\raw\jJ-zWCw85qA\jJ-zWCw85qA.mp4"
```

---

## 2. OpenShorts (Docker OpusClip alternative)

Requires **Docker Desktop** running (engine started). On Windows that means:

1. Enable **Virtual Machine Platform** and **WSL** (admin PowerShell). Features may show `Enabled` immediately, but you still need a **full Windows reboot once** before Docker’s engine can start — restarting Docker Desktop alone is not enough:
   ```powershell
   Enable-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform -All -NoRestart
   Enable-WindowsOptionalFeature -Online -FeatureName Microsoft-Windows-Subsystem-Linux -All -NoRestart
   # After reboot:
   wsl --set-default-version 2
   ```
2. After reboot, start Docker Desktop and wait until the engine is running (not “Engine stopped” / “Virtual Machine Platform is not enabled”).

```powershell
cd D:\speed-clipper\vendor\openshorts
copy .env.example .env
# Optional local LLM via Ollama (add to .env):
# LLM_BASE_URL=http://host.docker.internal:11434/v1
# LLM_MODEL=qwen2.5:7b
docker compose up --build
```

Open **http://localhost:5175** → Settings → paste **Gemini API key** (clipping)  
Optional: fal.ai / ElevenLabs only for AI-actor UGC Shorts.

Until VM Platform + reboot are done, OpenShorts/`docker compose` will wait — keep using speed-clipper / AutoClip locally in the meantime.

---

## 3. OpusClip (cloud)

Cannot self-host. Sign up and use the web app:

1. Open https://clip.opus.pro  
2. Create account / Brand Kit  
3. Upload or paste a YouTube URL you have rights to  
4. Export Shorts (watch free-tier watermark / minute limits)

Launcher: `scripts\open_opusclip.ps1`

---

## Credentials still needed from you

1. **Gemini API key** — OpenShorts (and optional AutoClip cloud ranking): https://aistudio.google.com/apikey  
2. **OpusClip account** — email login on their site  
3. Optional: `OPENAI_API_KEY` / Anthropic for better AutoClip picks than local 7B  

Ollama `qwen2.5:7b` is already available for fully local AutoClip / speed-clipper.

---

## When to use which

- **speed-clipper** — channel automation, LIVE mode, review queue, risk flags, Ducky Hindi weights  
- **AutoClip** — one-off YouTube/file → polished UI review + speaker tracking  
- **OpenShorts** — full Opus-like dashboard (clips + UGC + YT studio) if Docker is OK  
- **OpusClip** — fastest cloud quality when you accept subscription / watermarks  
