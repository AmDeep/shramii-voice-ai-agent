"""Guarded offline quality gate for a clean checkout and isolated virtualenv."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
STEPS = [
    ("Dependency consistency", ["-m", "pip", "check"], 60),
    ("Offline unit + integration tests",
     ["-m", "pytest", "-q", "-ra", "-p", "no:cacheprovider", "tests/unit", "tests/integration"], 180),
    ("Mandatory E01-E08 simulator", ["-m", "app.ui.simulator"], 90),
]
EXTERNAL_ENV_PREFIXES = ("POSTGRES_", "LANGSMITH_", "LANGCHAIN_", "GOOGLE_", "GEMINI_")
EXTERNAL_ENV_NAMES = {"DATABASE_URL", "MONGODB_URI", "PYTEST_ADDOPTS", "PYTHONPATH"}


def offline_environment(source: dict[str, str]) -> dict[str, str]:
    """Ignore inherited provider/DB configuration; force local deterministic mode."""
    env = {
        key: value for key, value in source.items()
        if key.upper() not in EXTERNAL_ENV_NAMES
        and not key.upper().startswith(EXTERNAL_ENV_PREFIXES)
    }
    env.update(
        APP_ENV="mock", MOCK_MODE="true", GOOGLE_LLM_ENABLED="false",
        LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
        SHRAMII_TEST_POSTGRES="false", PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
    )
    return env


def isolated_venv(prefix: Path) -> bool:
    cfg = prefix / "pyvenv.cfg"
    if not cfg.is_file():
        return False
    entries = {}
    for line in cfg.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            entries[key.strip().lower()] = value.strip().lower()
    return entries.get("include-system-site-packages") == "false"


def run_pipeline(*, root: Path, python: str, env: dict[str, str]) -> int:
    """Check each gate in order, propagate exact nonzero exit, and bound hangs."""
    print("Offline: model calls/tracing/database tests disabled.", flush=True)
    print("NOT RUN: hosted PostgreSQL concurrency, browser/media, Gemini, Atlas, LangSmith.", flush=True)
    for label, arguments, timeout in STEPS:
        print(f"\n== {label} ==", flush=True)
        started = monotonic()
        try:
            completed = subprocess.run(
                [python, "-B", "-X", "utf8", *arguments],
                cwd=root, env=env, timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            print(f"{label}: TIMEOUT ({timeout}s), exit 124", flush=True)
            return 124
        except OSError:
            print(f"{label}: unable to launch command, exit 1", flush=True)
            return 1
        result = completed.returncode
        print(f"{label}: exit {result}, elapsed {monotonic()-started:.1f}s", flush=True)
        if result:
            return result if result > 0 else 1
    print("All three selected offline gates passed.", flush=True)
    return 0


def main() -> int:
    if (ROOT / ".env").exists():
        print("Use a clean checkout without .env for this offline gate.", flush=True)
        return 2
    if not isolated_venv(Path(sys.prefix)):
        print("Use a fresh virtualenv with include-system-site-packages=false.", flush=True)
        return 2
    return run_pipeline(root=ROOT, python=sys.executable, env=offline_environment(dict(os.environ)))


if __name__ == "__main__":
    raise SystemExit(main())
