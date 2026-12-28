"""Keep pytest offline except for explicitly requested PostgreSQL tests."""

import os

os.environ.update(
    APP_ENV="mock",
    MOCK_MODE="true",
    GOOGLE_LLM_ENABLED="false",
    LANGSMITH_TRACING="false",
    LANGCHAIN_TRACING_V2="false",
)
