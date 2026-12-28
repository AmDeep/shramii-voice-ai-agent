"""LangChain chat-model adapter: Google Gemini via GOOGLE_API_KEY.

Configured but dormant unless GOOGLE_API_KEY is set in the environment and the
langchain-google-genai package is installed.

- Model: Gemini Flash-Lite (GOOGLE_LLM_MODEL, default gemini-3.5-flash-lite), temperature 0.
- Free quota only, bounded calls, no automatic paid fallback.
- Missing key / missing package -> not configured; callers keep the
  deterministic keyword extraction. No key values are logged or returned.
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


def is_configured() -> bool:
    """True only when GOOGLE_API_KEY is set and the provider package is installed."""
    return (
        _HAS_GOOGLE
        and os.getenv("GOOGLE_LLM_ENABLED", "false").lower() == "true"
        and bool(os.getenv("GOOGLE_API_KEY"))
    )


def get_chat_model(model: Optional[str] = None, temperature: float = 0.0):
    """Return a ChatGoogleGenerativeAI instance, or None when not configured.

    Never reads or logs the key value.
    """
    if not is_configured():
        return None
    assert ChatGoogleGenerativeAI is not None
    return ChatGoogleGenerativeAI(
        model=model or os.getenv("GOOGLE_LLM_MODEL", "gemini-3.5-flash-lite"),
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
    return os.getenv("GOOGLE_LLM_MODEL", "gemini-3.5-flash-lite")


__all__ = ["is_configured", "get_chat_model", "configured_model_name"]
