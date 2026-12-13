"""Thin Ollama HTTP client used for metadata generation."""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from typing import Any

logger = logging.getLogger("speed_clipper")


def chat(
    prompt: str,
    *,
    model: str,
    base_url: str = "http://127.0.0.1:11434",
    temperature: float = 0.4,
    format_json: bool = True,
    timeout: int = 300,
) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "stream": False,
        "options": {"temperature": temperature, "num_predict": 2048},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You write catchy YouTube Shorts packaging. "
                    "Respond with valid JSON only when asked for JSON."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }
    if format_json:
        payload["format"] = "json"

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Ollama unreachable at {base_url}. Start the Ollama app and pull the model. ({e})"
        ) from e

    content = ((body.get("message") or {}).get("content")) or body.get("response") or ""
    if not str(content).strip():
        raise RuntimeError(f"Empty Ollama response: {body}")
    return str(content)


def ensure_model(model: str, base_url: str = "http://127.0.0.1:11434") -> None:
    """Check that the model exists locally; raise a clear error if not."""
    req = urllib.request.Request(f"{base_url.rstrip('/')}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Ollama is not running at {base_url}. Open the Ollama app first. ({e})"
        ) from e

    names = {m.get("name") for m in body.get("models", [])}
    # Ollama may report "llama3.1:8b" or "llama3.1:latest"
    if model in names or any(n.startswith(model.split(":")[0] + ":") and model in n for n in names):
        return
    if any(model == n or n.startswith(model) for n in names):
        return
    raise RuntimeError(
        f"Ollama model {model!r} is not installed. Run: ollama pull {model}\n"
        f"Installed models: {sorted(names) or '(none)'}"
    )
