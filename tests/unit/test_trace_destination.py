import os
from types import SimpleNamespace
from unittest.mock import Mock, call
from uuid import UUID

import pytest
from langsmith import agent_address, get_tracing_context, tracing_context
from langsmith.utils import LangSmithAuthError, LangSmithNotFoundError

from app import config
from app.ui import verify_live
from app.ui.verify_live import _agent_session, _error_status


@pytest.fixture(autouse=True)
def isolated_destinations(monkeypatch):
    for key in (*config._LEGACY_DESTINATIONS, "LANGSMITH_AGENT_ID", "LANGSMITH_AGENT_ENVIRONMENT"):
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key)


def test_native_address_discards_all_legacy_destinations(monkeypatch):
    monkeypatch.setattr(config, "dotenv_values", lambda _: {
        "LANGSMITH_AGENT_ID": "fixture-agent",
        "LANGSMITH_AGENT_ENVIRONMENT": "production",
        "LANGSMITH_PROJECT": "stale-dotenv-project",
    })
    monkeypatch.setenv("LANGSMITH_AGENT_ENVIRONMENT", "local")
    monkeypatch.setenv("LANGCHAIN_PROJECT", "stale-process-project")
    monkeypatch.setenv("LANGCHAIN_SESSION", "stale-process-session")
    config.load_environment()

    assert not config._LEGACY_DESTINATIONS.intersection(os.environ)
    address = agent_address(os.environ["LANGSMITH_AGENT_ID"], os.environ["LANGSMITH_AGENT_ENVIRONMENT"])
    with tracing_context(enabled=False, address=address):
        context = get_tracing_context()
        assert context["address"] == agent_address("fixture-agent", "local")
        assert context["project_name"] is None and context["enabled"] is False


def test_legacy_project_only_config_keeps_process_override(monkeypatch):
    monkeypatch.setattr(config, "dotenv_values", lambda _: {"LANGSMITH_PROJECT": "file-project"})
    monkeypatch.setenv("LANGCHAIN_PROJECT", "process-project")
    config.load_environment()
    assert os.environ["LANGSMITH_PROJECT"] == os.environ["LANGCHAIN_PROJECT"] == "process-project"


def test_registry_lookup_uses_only_the_selected_environment():
    local_session = "e822d984-76c7-4d0a-8e09-1c9d083e4775"

    def retrieve(identifier):
        assert identifier == "fixture-agent"
        return SimpleNamespace(id=identifier, environments=[
            SimpleNamespace(environment="PRODUCTION", tracer_session_id="unrelated"),
            SimpleNamespace(environment="LOCAL", tracer_session_id=local_session),
        ])

    client = SimpleNamespace(agents=SimpleNamespace(retrieve=retrieve))
    assert _agent_session(client, agent_address("fixture-agent", "local")) == UUID(local_session)
    with pytest.raises(ValueError, match="not visible"):
        _agent_session(client, agent_address("fixture-agent", "staging"))


def test_http_error_summary_omits_response_body():
    error = RuntimeError("403 Client Error: Forbidden, synthetic confidential detail")
    assert _error_status(error) == "HTTP 403"


def test_trace_read_back_retries_same_id_until_indexed(monkeypatch):
    run_id = UUID(int=1)
    saved = object()
    client = Mock()
    client.read_run.side_effect = [LangSmithNotFoundError("not indexed"), saved]
    pause = Mock()
    monkeypatch.setattr(verify_live, "sleep", pause)

    assert verify_live._read_indexed_run(client, run_id) is saved
    assert client.mock_calls == [call.read_run(run_id), call.read_run(run_id)]
    pause.assert_called_once_with(1)


def test_trace_read_back_stops_after_bounded_not_found_wait(monkeypatch):
    client = Mock()
    client.read_run.side_effect = LangSmithNotFoundError("not indexed")
    pause = Mock()
    monkeypatch.setattr(verify_live, "sleep", pause)

    with pytest.raises(LangSmithNotFoundError):
        verify_live._read_indexed_run(client, UUID(int=1))
    assert client.read_run.call_count == 5
    assert pause.call_args_list == [call(1), call(2), call(4), call(8)]


def test_trace_read_back_does_not_retry_auth_error(monkeypatch):
    client = Mock()
    client.read_run.side_effect = LangSmithAuthError("forbidden")
    pause = Mock()
    monkeypatch.setattr(verify_live, "sleep", pause)

    with pytest.raises(LangSmithAuthError):
        verify_live._read_indexed_run(client, UUID(int=1))
    client.read_run.assert_called_once()
    pause.assert_not_called()
