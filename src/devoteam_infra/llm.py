"""LLM provider abstraction (ollama / mistral / openai / anthropic)."""

from __future__ import annotations

import os
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel

_DEFAULT_MODELS = {
    "ollama":    "mistral:7b-instruct",
    "mistral":   "mistral-small-latest",
    "openai":    "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
}


def _float_env(name: str, default: float) -> float:
    """Read a float from an environment variable, falling back to ``default``."""
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def get_chat_model(**overrides: Any) -> BaseChatModel:
    """Return a chat model configured from ``LLM_*`` env vars (or overrides)."""
    provider = (overrides.pop("provider", None) or os.environ.get("LLM_PROVIDER", "ollama")).lower()
    model = overrides.pop("model", None) or os.environ.get("LLM_MODEL") or _DEFAULT_MODELS[provider]
    temperature = overrides.pop("temperature", None)
    if temperature is None:
        temperature = _float_env("LLM_TEMPERATURE", 0.1)

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        base_url = os.environ.get("LLM_BASE_URL", "http://localhost:11434")
        return ChatOllama(
            model=model,
            base_url=base_url,
            temperature=temperature,
            format="json",
            **overrides,
        )

    if provider == "mistral":
        from langchain_mistralai import ChatMistralAI

        return ChatMistralAI(model=model, temperature=temperature, **overrides)

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, temperature=temperature, **overrides)

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=model, temperature=temperature, **overrides)

    raise ValueError(
        f"Unknown LLM_PROVIDER={provider!r}. "
        "Supported: ollama (default), mistral, openai, anthropic."
    )
