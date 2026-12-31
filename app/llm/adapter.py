"""LangChain chat-model adapter: Gemini (default) or xAI Grok (opt-in).

Provider selection is explicit and dormant by default, so the offline
reviewer path is unchanged:

- ``LLM_PROVIDER=gemini`` (default): Google Gemini via ``GOOGLE_API_KEY``,
  only when ``GOOGLE_LLM_ENABLED=true``. Model ``GOOGLE_LLM_MODEL``
  (default ``gemini-3.5-flash-lite``).
- ``LLM_PROVIDER=grok``: xAI Grok via ``XAI_API_KEY``, only when
  ``GROK_LLM_ENABLED=true``. Model ``GROK_LLM_MODEL`` (default
  ``grok-4.3``, the cheapest general Grok model). Grok's API is
  OpenAI-compatible at ``https://api.x.ai/v1`` and is prepaid per token;
  there is no free API tier, so this stays off until credits exist.

Missing key / missing package / disabled flag -> not configured; callers
keep the deterministic keyword extraction. No key values are logged or
returned, and there is no automatic paid fallback between providers.
"""

from __future__ import annotations

import os
from typing import Optional

_HAS_GOOGLE = False
try:
    from langchain_google_genai import (
        ChatGoogleGenerativeAI,  # type: ignore[import-not-found]
    )
    _HAS_GOOGLE = True
except ImportError:  # pragma: no cover — optional provider package
    ChatGoogleGenerativeAI = None  # type: ignore[assignment, misc]

_HAS_OPENAI = False
try:
    from langchain_openai import ChatOpenAI  # type: ignore[import-not-found]
    _HAS_OPENAI = True
except ImportError:  # pragma: no cover — optional provider package
    ChatOpenAI = None  # type: ignore[assignment, misc]

GROK_BASE_URL = "https://api.x.ai/v1"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GROK_MODEL = "grok-4.3"


def provider() -> str:
    """Selected provider name: ``grok`` only when explicitly chosen."""
    return "grok" if os.getenv("LLM_PROVIDER", "gemini").lower() == "grok" else "gemini"


def _enabled(flag: str) -> bool:
    return os.getenv(flag, "false").lower() == "true"


def is_configured() -> bool:
    """True only when the selected provider is enabled, keyed, and installed."""
    if provider() == "grok":
        return _HAS_OPENAI and _enabled("GROK_LLM_ENABLED") and bool(os.getenv("XAI_API_KEY"))
    return _HAS_GOOGLE and _enabled("GOOGLE_LLM_ENABLED") and bool(os.getenv("GOOGLE_API_KEY"))


def get_chat_model(model: Optional[str] = None, temperature: float = 0.0):
    """Return the selected provider's chat model, or None when not configured.

    Never reads or logs the key value.
    """
    if not is_configured():
        return None
    if provider() == "grok":
        assert ChatOpenAI is not None
        return ChatOpenAI(
            model=model or os.getenv("GROK_LLM_MODEL", DEFAULT_GROK_MODEL),
            api_key=os.environ["XAI_API_KEY"],
            base_url=GROK_BASE_URL,
            temperature=temperature,
            max_retries=0,
            timeout=25,
        )
    assert ChatGoogleGenerativeAI is not None
    return ChatGoogleGenerativeAI(
        model=model or os.getenv("GOOGLE_LLM_MODEL", DEFAULT_GEMINI_MODEL),
        api_key=os.environ["GOOGLE_API_KEY"],
        vertexai=False,
        temperature=temperature,
        max_retries=0,
        timeout=25,
    )


def configured_model_name() -> Optional[str]:
    """Model name that would be used in live mode (display-safe, no secrets)."""
    if not is_configured():
        return None
    if provider() == "grok":
        return os.getenv("GROK_LLM_MODEL", DEFAULT_GROK_MODEL)
    return os.getenv("GOOGLE_LLM_MODEL", DEFAULT_GEMINI_MODEL)


__all__ = ["is_configured", "get_chat_model", "configured_model_name", "provider"]
