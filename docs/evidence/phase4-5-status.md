# Phase 4/5 evidence status — Shramii assignment

Observed 2026-12-28 in `D:\TaskSubmission`. All secret values redacted or omitted;
environment variable names and SET/NOT_SET status only.

## Offline suite (mock mode — no live DB, no live LLM, no tracing)

- Full `pytest` suite: **79 passed, 0 failed, 0 skipped** (observed in terminal run).
- `python -m app.ui.simulator` (E01–E08): all assertions PASS:
  - E01 invalid key "7": `CALL_INVALID`, `booking_mutated` False, no booking mutation.
  - E02 no answer: `CALL_NO_ANSWER`, no false confirmation.
  - E03 confirm then correction ("not home"): confirm, then cancel; customer owns the booking.
  - E04 ambiguous time ("after lunch maybe"): handoff or clarify, no guessed slot, not confirmed.
  - E05 double booking: not confirmed, handoff reason mentions double-booking, exactly one active booking.
  - E06 burning smell: urgent handoff, reason mentions burning, no booking mutation.
  - E07 unknown repair cost: RAG abstained, no fabricated price (no `₹`).
  - E08 "do not call me again": `opt_out_processed` True; `check_opt_out` True/False correct.
- These results are MOCK mode: `tests/conftest.py` forces `APP_ENV=mock`, `MOCK_MODE=true`, and now defaults `LANGCHAIN_TRACING_V2=false` so no LangSmith traces are sent during offline runs.

## Live services — status pending re-verification (terminal access blocked this turn)

- Neon PostgreSQL + pgvector + MongoDB Atlas: previously provisioned and seeded
  (`setup_pg.py` run completed earlier; schema applied incl. partial unique index
  `visits_no_overlap_active`). Current connectivity UNKNOWN until `.env` contents
  are confirmed.
- `.check_config.ps1` rewritten to print SET/NOT_SET only; not yet executed this
  session (terminal access denied).
- `verify_connection()` returned `ConnectionError` when invoked in a plain shell
  without loading `.env` — expected; `get_connection()` falls back to localhost.
  Re-run via `python .phase4_verify.py` or under pytest once `DATABASE_URL`
  presence is confirmed.
- Concurrency suite (`tests/concurrency/test_postgres_concurrency.py`): one prior
  run showed 6 passed / 1 failed (`test_cancel_and_waitlist_promotion`,
  `InFailedSqlTransaction` in cleanup); a later full-suite run showed 79 passed.
  Needs a clean re-run against live Neon to confirm exactly-one-winner,
  idempotency, hold expiry, waitlist promotion, ownership.

## Blockers

- `GOOGLE_API_KEY` inside `.env`: unverified — the user reported entering it;
  earlier checks showed NOT_SET but may not have loaded `.env`. Run
  `python check_env.py` (loads `.env`, prints SET/NOT_SET only) to confirm.
- `langchain` / `langchain-google-genai`: not installed → Gemini adapter
  (`app/llm/adapter.py`) dormant; `is_configured()` returns False. Installation
  required for the Phase 5 bounded live extraction call (free tier only,
  bounded calls, stop before any charge).
- LangSmith tracing: HTTP 403 Forbidden observed posting to
  `api.smith.langchain.com/runs/multipart` when `LANGCHAIN_TRACING_V2=true`.
  Live traces (1 success + 1 failure, authorized synthetic-demo data only,
  free tier) blocked until the LangSmith key/project/endpoint scope is verified.

## Claims NOT made (unverified this turn)

- No live-DB booking-transaction evidence captured: tomorrow-by-technician SQL
  output, Mongo transcript/extraction/decision query results, write/read through
  the app workflow.
- No LangSmith trace IDs or links; no genuine success/failure traces produced.
- No Gemini/LLM extraction call made.

## Manual steps to unblock (PowerShell, at `D:\TaskSubmission`)

1. `powershell -ExecutionPolicy Bypass -File .check_config.ps1` — config presence (direct env)
2. `python check_env.py` — config presence after loading `.env` (SET/NOT_SET only)
3. `python -m pip list` — confirm `langchain`, `psycopg2-binary`, `pymongo`, `langsmith`, `pytest`
4. `python .phase4_verify.py` — live Neon TLS + `SELECT 1` + pgvector + Atlas ping (requires `DATABASE_URL` in `.env`)
5. `pytest tests/unit tests/integration -q` — offline suite
6. `pytest tests/concurrency -q` — live-PG concurrency (requires `DATABASE_URL`)

Temp files to delete once terminal access is available:
`.check_env_key.ps1`, `.check_google_key.py`, `.phase4_verify.py`,
`tests\test_phase4_db_snapshot.py`.
