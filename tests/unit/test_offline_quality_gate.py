"""Unit tests for local/CI gate orchestration, without recursive pytest."""
from pathlib import Path
from types import SimpleNamespace
import subprocess

from scripts import offline_quality as gate


def test_offline_flags_override_external_environment():
    original = {
        "APP_ENV":"development", "MOCK_MODE":"false",
        "GOOGLE_API_KEY":"synthetic-value", "LANGSMITH_API_KEY":"synthetic-value",
        "DATABASE_URL":"synthetic-value", "MONGODB_URI":"synthetic-value",
        "POSTGRES_HOST":"synthetic", "SHRAMII_TEST_POSTGRES":"true",
        "LANGCHAIN_TRACING_V2":"true", "PYTEST_ADDOPTS":"tests/concurrency",
    }
    env = gate.offline_environment(original)
    assert env["APP_ENV"] == "mock" and env["MOCK_MODE"] == "true"
    assert env["GOOGLE_LLM_ENABLED"] == "false"
    assert env["LANGSMITH_TRACING"] == env["LANGCHAIN_TRACING_V2"] == "false"
    assert env["SHRAMII_TEST_POSTGRES"] == "false"
    for key in ("GOOGLE_API_KEY", "LANGSMITH_API_KEY", "DATABASE_URL", "MONGODB_URI",
                "POSTGRES_HOST", "PYTEST_ADDOPTS"):
        assert key not in env
    assert original["APP_ENV"] == "development"


def test_exact_nonzero_exit_stops_gate(monkeypatch, tmp_path, capsys):
    calls = []
    def invoke(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0 if len(calls) == 1 else 7)
    monkeypatch.setattr(gate.subprocess, "run", invoke)
    assert gate.run_pipeline(root=tmp_path, python="python-synthetic", env={}) == 7
    assert len(calls) == 2
    assert calls[0][0][4:] == ["-m", "pip", "check"]
    assert calls[1][0][-2:] == ["tests/unit", "tests/integration"]
    assert calls[1][1]["timeout"] == 180
    assert "exit 7" in capsys.readouterr().out


def test_timeout_is_failure_not_skipped_success(monkeypatch, tmp_path, capsys):
    def expired(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
    monkeypatch.setattr(gate.subprocess, "run", expired)
    assert gate.run_pipeline(root=tmp_path, python="python-synthetic", env={}) == 124
    assert "TIMEOUT" in capsys.readouterr().out


def test_all_three_steps_pass(monkeypatch, tmp_path, capsys):
    calls = []
    def invoke(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(gate.subprocess, "run", invoke)
    assert gate.run_pipeline(root=tmp_path, python="python-synthetic", env={}) == 0
    assert len(calls) == 3
    assert calls[-1][-2:] == ["-m", "app.ui.simulator"]
    out = capsys.readouterr().out
    assert "NOT RUN" in out and "All three selected offline gates passed." in out


def test_isolated_environment_config_rejects_inherited_packages(tmp_path):
    cfg = tmp_path / "pyvenv.cfg"
    assert not gate.isolated_venv(tmp_path)
    cfg.write_text("include-system-site-packages = true")
    assert not gate.isolated_venv(tmp_path)
    cfg.write_text("include-system-site-packages = false")
    assert gate.isolated_venv(tmp_path)
