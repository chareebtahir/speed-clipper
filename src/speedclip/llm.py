"""Configurable LLM: OpenAI, Gemini, or local Ollama. Tracks token cost estimates."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

import requests

from .config import resolve_llm_provider

log = logging.getLogger("speedclip.llm")


@dataclass
class LLMUsage:
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_usd: float = 0.0
    calls: int = 0

    def add(self, inp: int, out: int, usd: float) -> None:
        self.input_tokens += inp
        self.output_tokens += out
        self.estimated_usd += usd
        self.calls += 1


@dataclass
class LLMClient:
    cfg: dict[str, Any]
    usage: LLMUsage = field(init=False)

    def __post_init__(self) -> None:
        self.provider = resolve_llm_provider(self.cfg)
        llm = self.cfg.get("llm") or {}
        if self.provider == "openai":
            self.model = llm.get("openai_model", "gpt-4o-mini")
        elif self.provider == "gemini":
            self.model = llm.get("gemini_model", "gemini-2.0-flash")
        else:
            self.provider = "ollama"
            self.model = llm.get("ollama_model", "qwen2.5:7b")
        self.usage = LLMUsage(provider=self.provider, model=self.model)
        log.info("LLM provider=%s model=%s", self.provider, self.model)

    def complete(self, prompt: str, system: str | None = None, temperature: float = 0.4) -> str:
        if self.provider == "openai":
            text, inp, out = self._openai(prompt, system, temperature)
        elif self.provider == "gemini":
            text, inp, out = self._gemini(prompt, system, temperature)
        else:
            text, inp, out = self._ollama(prompt, system, temperature)
        usd = self._estimate_cost(inp, out)
        self.usage.add(inp, out, usd)
        return text

    def complete_json(self, prompt: str, system: str | None = None) -> dict[str, Any]:
        raw = self.complete(prompt, system=system, temperature=0.3)
        return parse_json_loose(raw)

    def cost_summary(self) -> dict[str, Any]:
        return {
            "provider": self.usage.provider,
            "model": self.usage.model,
            "calls": self.usage.calls,
            "input_tokens": self.usage.input_tokens,
            "output_tokens": self.usage.output_tokens,
            "estimated_usd": round(self.usage.estimated_usd, 5),
        }

    def _estimate_cost(self, inp: int, out: int) -> float:
        llm = self.cfg.get("llm") or {}
        cin = (llm.get("cost_per_1k_input_tokens") or {}).get(self.provider, 0.0)
        cout = (llm.get("cost_per_1k_output_tokens") or {}).get(self.provider, 0.0)
        return (inp / 1000.0) * float(cin) + (out / 1000.0) * float(cout)

    def _openai(self, prompt: str, system: str | None, temperature: float) -> tuple[str, int, int]:
        from openai import OpenAI

        key = (self.cfg.get("llm") or {}).get("_openai_api_key")
        if not key:
            raise RuntimeError("OPENAI_API_KEY missing. Add it to .env or switch llm.provider.")
        client = OpenAI(api_key=key)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            messages=messages,
        )
        text = resp.choices[0].message.content or ""
        usage = resp.usage
        inp = int(getattr(usage, "prompt_tokens", 0) or 0)
        out = int(getattr(usage, "completion_tokens", 0) or 0)
        return text, inp, out

    def _gemini(self, prompt: str, system: str | None, temperature: float) -> tuple[str, int, int]:
        from google import genai

        key = (self.cfg.get("llm") or {}).get("_gemini_api_key")
        if not key:
            raise RuntimeError("GEMINI_API_KEY missing. Add it to .env or switch llm.provider.")
        client = genai.Client(api_key=key)
        full = f"{system}\n\n{prompt}" if system else prompt
        resp = client.models.generate_content(
            model=self.model,
            contents=full,
            config={"temperature": temperature, "response_mime_type": "application/json"},
        )
        text = resp.text or ""
        # Gemini usage metadata when available
        meta = getattr(resp, "usage_metadata", None)
        inp = int(getattr(meta, "prompt_token_count", 0) or estimate_tokens(full))
        out = int(getattr(meta, "candidates_token_count", 0) or estimate_tokens(text))
        return text, inp, out

    def _ollama(self, prompt: str, system: str | None, temperature: float) -> tuple[str, int, int]:
        base = (self.cfg.get("llm") or {}).get("ollama_base_url", "http://127.0.0.1:11434")
        payload = {
            "model": self.model,
            "prompt": prompt if not system else f"{system}\n\n{prompt}",
            "stream": False,
            "options": {"temperature": temperature},
            "format": "json",
        }
        r = requests.post(f"{base.rstrip('/')}/api/generate", json=payload, timeout=600)
        r.raise_for_status()
        data = r.json()
        text = data.get("response") or ""
        inp = int(data.get("prompt_eval_count") or estimate_tokens(payload["prompt"]))
        out = int(data.get("eval_count") or estimate_tokens(text))
        return text, inp, out


def estimate_tokens(text: str) -> int:
    # Rough heuristic ~4 chars/token
    return max(1, len(text) // 4)


def parse_json_loose(raw: str) -> dict[str, Any]:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise
