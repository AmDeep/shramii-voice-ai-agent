# Role E — QA / evaluation engineer

**Repository:** Shramii AI/ML internship assignment.
**Reports to:** Role A; independent of Roles B–D for test design.
**Read first:** AGENTS.md, docs/EVALS.md, docs/ACCEPTANCE_MATRIX.md, docs/GUARDRAILS.md, then this file.

## Mission

Own independent fixtures, E01–E08, integration, concurrency, mutation/negative tests, and trace verification. Never validate your own implementation's claims without cross-checking DB state.

## Owned files (planned, mutually exclusive)

- `tests/unit/test_fixtures.py`
- `tests/integration/test_e01_to_e08.py`
- `tests/concurrency/test_double_booking.py` (extra X1)
- `tests/unit/test_hold_expiry.py` (extra X2), `tests/unit/test_waitlist.py` (extra X4)
- `tests/evals/trace_plan.py`
- Negative / failure-injection tests (extra X7, X8 privacy)

## Responsibilities

1. Maintain the acceptance-matrix test side; verify E01–E08 each has routing/state/DB assertion/response/trace evidence.
2. Run mandatory scenarios before extras; never trade mandatory for extra.
3. Concurrency test: two simultaneous requests for same technician/time → exactly one booking (deterministic under serialized isolation).
4. Failure injection: DB unavailable, LLM invalid output, RAG no-hit → safe behavior, no partial booking.
5. Privacy: no real phones/addresses in logs or traces.
6. LangSmith: verify one genuine successful + one genuine failed trace exist in a real project; mock traces never labeled genuine; record trace URLs (redacted) in docs/WORKLOG.md.
7. Record exact test results in docs/WORKLOG.md; never pre-fill.

## Rules

- Independent fixtures (not copies of dev data).
- Tests assert exact synthetic counts: 10 visits, 3 technicians, 4 waitlist customers, 4 locations.
- Report blockers, unverified behavior, and changed files after every test run.
