# docs/PHASES.md — Dependency-aware phased implementation plan

**Status:** Planned (Phase Zero complete; Phase 1 awaiting GO/NO-GO).
**Owner:** Role A — Architecture / project lead (tracks); role owners execute.
**Cross-links:** docs/PRD.md, docs/TRD.md, docs/DESIGN.md, docs/ACCEPTANCE_MATRIX.md, docs/EVALS.md, docs/GUARDRAILS.md, docs/WORKLOG.md.
**Deadline:** 29 December 2026 ~18:03 IST. Today: 27 December 2026. Two working days; plan is intentionally front-loaded and scope-limited.

## Phase 0 — Documentation, roles, plan review (current)

**Objective:** Repository specification and multi-agent development system complete; GO/NO-GO checkpoint produced.
**Files owned:** README.md, AGENTS.md, .env.example, docs/*.md, .agents/roles/*.md, .skills/*.md, docs/GO_NO_GO.md.
**Tests:** none (documentation only).
**Exit criteria:** all documentation deliverables present; agent ownership matrix complete; skill definitions portable; GO/NO-GO recorded; user explicitly approves Phase 1.
**Evidence:** this document + file tree audit.
**Status:** Complete. Awaiting GO/NO-GO approval.

## Phase 1 — Skeleton, fixtures, DB schema, deterministic scheduler tests

**Objective:** Repo structure, synthetic fixtures (10 visits, 3 technicians, 4 waitlist customers, 4 locations), PostgreSQL + MongoDB schema/migrations, deterministic scheduling unit tests (claim/confirm/cancel, double-booking prevention, waitlist ranking, hold expiry, idempotency).
**Files owned:** Role B — `db/schema.sql`, `db/seed.py` (planned paths), `tests/unit/test_scheduler.py`; Role A — `app/workflow/state.py`; Role E — `tests/unit/test_fixtures.py`.
**Tests:** scheduler unit tests; fixture validity (10/3/4 counts); schema load test; idempotency test; hold-expiry test.
**Exit criteria:** scheduler tests pass deterministically; schema loads into local PostgreSQL; seed reproduces identical synthetic dataset; concurrency test skeleton present.
**Evidence:** test output + seeded DB dump (sanitized).
**Status:** Pending GO.

## Phase 2 — LangGraph workflow: calling / information / scheduling nodes

**Objective:** Three-node graph; conditional routing; human handoff interrupt; LangChain structured extraction (bilingual); DTMF 1/2/3 handling; invalid key / no-answer persistence.
**Files owned:** Role C — `app/agents/calling_agent.py`, `information_agent.py`, `scheduling_agent.py`, `app/workflow/graph.py`, `app/workflow/routing.py`; Role D — extraction schemas with `app/schemas/extraction.py`.
**Tests:** node-level unit tests; routing table coverage (confirm/cancel/reschedule/invalid/no_answer); bilingual extraction parity spot checks.
**Exit criteria:** graph runs end-to-end in mock mode; every route reaches a terminal state; structured output validated before any DB write.
**Evidence:** graph run log (sanitized), routing coverage matrix.

## Phase 3 — RAG, guardrails, handoff, opt-out, decision persistence

**Objective:** pgvector FAQ/price retrieval with abstention; burning-safety escalation; opt-out suppression; MongoDB transcript/decision documents; structured fields with provenance.
**Files owned:** Role D — `app/services/retrieval.py`, `app/services/guardrails.py`; Role B — MongoDB collections code `db/mongo.py`; Role C — handoff wiring in graph.
**Tests:** RAG hit vs no-hit; abstention behavior; burning-smell handoff; opt-out blocks contact; MongoDB document shape and human-handoff query.
**Exit criteria:** no fabricated prices anywhere; every unsafe/ambiguous input routes to handoff or safe reply; MongoDB queries return expected documents.
**Evidence:** retrieval test output, sample redacted MongoDB document.

## Phase 4 — Database integration, transactions, concurrency, waitlist, hold expiration

**Objective:** FastAPI thin API wired to PostgreSQL/MongoDB; atomic claim/confirm/cancel; partial unique index preventing overlapping bookings; concurrent booking test (two simultaneous requests, one winner); waitlist promotion on cancellation; hold expiry by DB time.
**Files owned:** Role B — `db/postgres.py`, transactions, indexes; Role C — `app/api/routes.py`, `app/api/main.py`; Role E — `tests/concurrency/test_double_booking.py`.
**Tests:** E01–E08 against real DB (mock mode for LLM); concurrency extra; waitlist promotion extra; hold expiration extra.
**Exit criteria:** all mandatory scenarios pass with DB assertions; concurrency test deterministic; API health checks DB connectivity.
**Evidence:** test results, SQL tomorrow-by-technician output, MongoDB sample document + handoff query output.

## Phase 5 — Evaluations, real LangSmith traces, independent review, fix loops

**Objective:** Run all eight required scenarios + extras; produce one genuine successful and one genuine failed LangSmith trace (authorized execution only); independent review (Role G); fix verified failures; update acceptance matrix and worklog.
**Files owned:** Role E — `tests/e2e/`, `tests/evals/`; Role F — evidence collection; Role G — review report.
**Tests:** E01–E08; concurrency; expired hold; repeated request; cancellation/waitlist promotion; Hindi/English parity; retrieval no-hit; DB/model failure; privacy controls.
**Exit criteria:** every mandatory scenario has expected routing/state/DB assertion/response/trace evidence; two real LangSmith traces linked in WORKLOG; reviewer sign-off; no unverified claims.
**Evidence:** LangSmith trace URLs (redacted), test report, review sign-off.

## Phase 6 — Reproducible repo, README, demo, diagrams, queries, interview prep

**Objective:** Finalize README, AGENTS.md alignment, demo script, 3-minute demo video (planned/recorded locally), workflow diagram, SQL + MongoDB queries copy-pasteable, JSONL examples, decision ADRs, worklog current.
**Files owned:** Role F — README, docs/DEMO_SCRIPT.md, demo video, diagram; Role A — docs/DECISIONS.md final pass; all roles — worklog entries.
**Exit criteria:** demo runs end-to-end in <3 minutes; all docs cross-linked; every requirement traced to code/test/demo/deliverable; repository reproducible from README quick-start.
**Evidence:** demo recording (local file, not published), final file tree, traceability matrix complete.

## Phase 7 — Optional (only if time and core quality allow)

Browser speech I/O or Redis availability cache. Never destabilize core. Explicitly not required for scoring.

## Critical path to deadline

Phase 0 (done) → GO → Phase 1 (scheduler) → Phase 4 (integration/concurrency) → Phase 5 (evals + traces + review) → Phase 6 (demo + docs). Phases 2–3 run between 1 and 4. If time is short, cut: Phase 7 entirely, optional hold (keep simple confirm/cancel), demo video polish. Never cut: E01–E08, real traces, double-booking prevention, guardrails.

## Estimate (not a guarantee)

| Phase | Effort | Earliest finish |
|---|---|---|
| 1 | 4–6 h | 27 Dec evening |
| 2–3 | 6–8 h | 28 Dec |
| 4 | 4–6 h | 28 Dec evening |
| 5 | 4–6 h | 29 Dec morning |
| 6 | 3–4 h | 29 Dec afternoon |
| Buffer | — | before 18:03 IST, 29 Dec |
