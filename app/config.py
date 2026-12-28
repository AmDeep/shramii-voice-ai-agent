"""Load local configuration before constructing database and provider clients."""

import os
from pathlib import Path

from dotenv import dotenv_values

_LEGACY_DESTINATIONS = {"LANGSMITH_PROJECT", "LANGCHAIN_PROJECT", "LANGCHAIN_SESSION"}


def load_environment() -> None:
    values = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    for key in ("LANGSMITH_AGENT_ID", "LANGSMITH_AGENT_ENVIRONMENT"):
        if values.get(key) is not None:
            os.environ.setdefault(key, values[key])
    agent_configured = any(
        os.getenv(key) for key in ("LANGSMITH_AGENT_ID", "LANGSMITH_AGENT_ENVIRONMENT")
    )
    aliases = ("API_KEY", "ENDPOINT", "WORKSPACE_ID", "TRACING")
    if agent_configured:
        for key in _LEGACY_DESTINATIONS:
            os.environ.pop(key, None)
    else:
        aliases += ("PROJECT",)
    for suffix in aliases:
        modern = f"LANGSMITH_{suffix}"
        legacy = f"LANGCHAIN_{'TRACING_V2' if suffix == 'TRACING' else suffix}"
        value = next(
            (source[key] for source in (os.environ, values)
             for key in (modern, legacy) if source.get(key) is not None),
            None,
        )
        if value is not None:
            os.environ[modern] = value
            os.environ[legacy] = value
    for key, value in values.items():
        if value is not None and not (agent_configured and key in _LEGACY_DESTINATIONS):
            os.environ.setdefault(key, value)


def mock_mode() -> bool:
    return (
        os.getenv("APP_ENV", "mock") == "mock"
        or os.getenv("MOCK_MODE", "false").lower() in {"1", "true", "yes"}
    )
