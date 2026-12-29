# Repeatable offline quality gate

Use a clean checkout with no .env file and a fresh isolated Python 3.13 virtual
environment. Install requirements.txt (binary wheels) and execute
scripts/offline_quality.py with that environment's Python. On Windows, for
example:

    python -m venv .venv-ci
    .\.venv-ci\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
    .\.venv-ci\Scripts\python.exe -B -X utf8 scripts/offline_quality.py

On Unix use .venv-ci/bin/python in place of the Windows executable path.

The script forces mock mode, turns off both tracing aliases and model
generation, removes inherited DB/provider configuration from child processes,
runs pip check, selected unit + integration pytest (tests/unit and
tests/integration), then the same E01-E08 simulator. Each subprocess has a
timeout and its nonzero exit fails the gate. Timeout is exit 124. Test and
simulator output is not swallowed.

The optional tests/concurrency PostgreSQL gate remains explicitly opt-in
(SHRAMII_TEST_POSTGRES=true with a disposable database setup); it is excluded
from the CI command. Browser/native speech and hosted Gemini, Neon, Atlas
and LangSmith evidence are also excluded and explicitly marked NOT RUN.
Excluded tests are not treated as passes. The workflow has no secret
references or production writes.

.github/workflows/offline-quality.yml runs this gate on an isolated Windows
runner after installing dependencies. It is a candidate workflow until
GitHub actually runs it and reports success; a local pass is not hosted CI
evidence.
