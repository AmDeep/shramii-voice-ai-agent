"""Provider selection for the LLM adapter: dormant by default, Grok opt-in."""

from app.llm import adapter


def _clear(monkeypatch):
    for name in (
        "LLM_PROVIDER",
        "GOOGLE_LLM_ENABLED",
        "GOOGLE_API_KEY",
        "GOOGLE_LLM_MODEL",
        "GROK_LLM_ENABLED",
        "XAI_API_KEY",
        "GROK_LLM_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)


def test_default_provider_is_gemini_and_dormant(monkeypatch):
    _clear(monkeypatch)
    assert adapter.provider() == "gemini"
    assert adapter.is_configured() is False
    assert adapter.get_chat_model() is None
    assert adapter.configured_model_name() is None


def test_grok_requires_explicit_enable_and_key(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setattr(adapter, "_HAS_OPENAI", True)
    monkeypatch.setenv("LLM_PROVIDER", "grok")
    assert adapter.is_configured() is False  # no enable flag, no key
    monkeypatch.setenv("GROK_LLM_ENABLED", "true")
    assert adapter.is_configured() is False  # still no key
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    assert adapter.is_configured() is True
    assert adapter.configured_model_name() == "grok-4.3"


def test_grok_model_points_at_xai_endpoint(monkeypatch):
    _clear(monkeypatch)
    captured = {}

    class FakeChatOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(adapter, "_HAS_OPENAI", True)
    monkeypatch.setattr(adapter, "ChatOpenAI", FakeChatOpenAI)
    monkeypatch.setenv("LLM_PROVIDER", "grok")
    monkeypatch.setenv("GROK_LLM_ENABLED", "true")
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")

    model = adapter.get_chat_model()
    assert isinstance(model, FakeChatOpenAI)
    assert captured["model"] == "grok-4.3"
    assert captured["base_url"] == "https://api.x.ai/v1"
    assert captured["max_retries"] == 0


def test_gemini_path_unchanged_when_selected(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setattr(adapter, "_HAS_GOOGLE", True)
    monkeypatch.setenv("GOOGLE_LLM_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    assert adapter.provider() == "gemini"
    assert adapter.is_configured() is True
    assert adapter.configured_model_name() == "gemini-3.5-flash-lite"
