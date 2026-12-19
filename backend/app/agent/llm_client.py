"""Unified OpenAI-compatible local LLM client (mlx_lm.server / Ollama / vLLM)."""

from __future__ import annotations

import re
from typing import Protocol

from openai import OpenAI

from backend.app.config import get_settings


def strip_code_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


class LLMBackend(Protocol):
    model_id: str
    adapter_version: str

    def chat(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 800) -> str: ...


class LocalOpenAIClient:
    """Zero-API-cost client targeting any local OpenAI-compatible server."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        model_id: str | None = None,
        api_key: str | None = None,
        adapter_version: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        settings = get_settings()
        self.base_url = base_url or settings.llm_base_url
        self.model_id = model_id or settings.resolve_local_model(settings.llm_model)
        self.adapter_version = adapter_version or settings.adapter_version
        self._client = OpenAI(
            base_url=self.base_url,
            api_key=api_key or settings.llm_api_key,
            timeout=timeout,
        )

    def chat(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 800) -> str:
        resp = self._client.chat.completions.create(
            model=self.model_id,
            temperature=0.0,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = resp.choices[0].message.content or ""
        return strip_code_fences(content)
