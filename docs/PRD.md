# docs/PRD.md — Product Requirements Document

**Status:** Planned (Phase Zero documentation). Not implemented.
**Owner:** Role A — Architecture / project lead.
**Requirement IDs:** R1–R12 (trace to docs/ACCEPTANCE_MATRIX.md).
**Cross-links:** AGENTS.md, docs/TRD.md, docs/DESIGN.md, docs/PHASES.md, docs/GUARDRAILS.md, docs/EVALS.md.

## 1. Assignment context

Shramii AI/ML internship assignment: an affordable bilingual (Hindi/English) home-appliance repair appointment assistant. The applicant must be able to understand and explain every design decision in a 20-minute review. Deadline: 29 December 2026, ~18:03 IST. Scoring weights: logic/testing 30, workflow 25, tools/databases/RAG 20, integration 15, code/documentation 10.

## 2. Personas

| Persona | Needs | Language |
|---|---|---|
| Customer (household) | Book, confirm, cancel, reschedule a repair visit; ask FAQ/price questions | Hindi or English (Hinglish allowed) |
| Technician | Receive a schedule for tomorrow; know skill/location fit | English (scheduled output) |
| Coordinator / human reviewer | Review ambiguous or urgent cases; accept or override recommendations | English |
| QA / evaluation engineer | Run E01–E08 and extras; verify DB state and traces | English |

## 3. Functional requirements

| ID | Requirement | Source | Owner |
|---|---|---|---|
| FR-01 | Synthetic data only: 10 booked visits for tomorrow, 3 technicians, 4 waiting-list customers; service area Paschim Bardhaman (Durgapur, Asansol, Raniganj, Andal mock locations) | AUTH 1 | B |
| FR-02 | Calling Agent: simulated outbound call; callee presses 1 = confirm, 2 = cancel, 3 = reschedule; save valid responses; save incorrect-key and no-answer outcomes; no booking mutation on invalid/no-answer | AUTH 2 | C |
| FR-03 | Information Agent: follow up on confirmation/rescheduling; collect appliance problem, address landmark, preferred time from Hindi or English input; emit validated structured JSON; handle corrections and ambiguity | AUTH 3 | C |
| FR-04 | Decision/Scheduling Agent: produce technician schedules; fill cancellation slots with eligible waitlisted customers; prevent double booking; route ambiguous or urgent cases to human review; every recommendation carries a concise reason | AUTH 4 | B/C |
| FR-05 | LangGraph for state, conditional routing, human handoff; LangChain for prompts and structured model output | AUTH 5 | C |
| FR-06 | RAG over a small synthetic FAQ and price list; grounded answers with retrieved evidence | AUTH 5 | D |
| FR-07 | LangSmith: one genuine successful trace and one genuine failed trace (real execution, never mocked) | AUTH 5 | E/F |
| FR-08 | PostgreSQL persists customers, visits, technicians, waitlist, call responses, schedules | AUTH 6 | B |
| FR-09 | MongoDB persists transcripts, extracted JSON, decisions | AUTH 6 | B/D |
| FR-10 | Demonstrable SQL: tomorrow's schedule by technician | AUTH 6 | B |
| FR-11 | Demonstrable saved MongoDB document + MongoDB human-handoff query | AUTH 6 | D |
| FR-12 | Text simulation sufficient; optional browser speech I/O is a later enhancement | AUTH 7 | F |
| FR-13 | Ten bilingual Hindi/English JSONL examples; no fine-tuning | AUTH 8 | F |
| FR-14 | Reproducible repository + README, 3-minute demo video, two actual LangSmith traces, workflow diagram, one-page no-code integration design, results of all eight scenarios + examples + queries | AUTH 9 | F |
| FR-15 | Python, FastAPI thin demo API, LangGraph, LangChain, LangSmith, PostgreSQL + pgvector, MongoDB; compatible stable versions; inexpensive local setup | AUTH 10 | A/B |
| FR-16 | Model outputs are untrusted suggestions; never direct SQL or unrestricted actions | Constraint | C |
| FR-17 | Relational storage of locations/skills/technicians; indexes on location, skill, date, availability | Constraint | B |
| FR-18 | Asia/Kolkata time zone; injectable clock | Constraint | B/C |
| FR-19 | Transactional scheduling: atomic claim/confirm/cancel; constraints preventing overlapping active bookings per technician; deterministic ranking; waitlist eligibility; safe retries/idempotency | Constraint | B |
| FR-20 | Concurrency test: two simultaneous requests for same technician/time; exactly one booking succeeds | Constraint | E |
| FR-21 | Optional bounded hold AVAILABLE → HELD → CONFIRMED; expiry by authoritative DB time; safe release; reject stale confirmations; Redis may cache only | Constraint | B |
| FR-22 | Structured validated fields; provenance to retrieved FAQ evidence; explicit inability to answer; human handoff for urgent/unclear; opt-out suppresses subsequent simulated contact | Constraint | C/D |
| FR-23 | No invented pricing, confidence guarantees, or medical/repair safety instructions; burning smell → safety guidance + escalation only | Constraint | D |
| FR-24 | Secrets in env vars; .env.example without real keys; redacted traces; minimal logs; no real addresses/phones; no raw prompts/credentials in commits | Constraint | A |
| FR-25 | Three graph agents/nodes; reusable pure business logic; typed schemas; deterministic DB transactions; separate LLM behavior from scheduling rules | Constraint | C |
| FR-26 | Mock/fixture mode for reproducible offline development; real LangSmith traces need authorized execution | Constraint | C/E |

## 4. Non-functional requirements

- **Correctness over coverage:** deterministic booking rules must be exact; LLM nodes are validated structurally, not probabilistically.
- **Local-first:** PostgreSQL and MongoDB run locally; no cloud accounts required for development.
- **Observable:** every graph run emits LangSmith traces; every DB mutation is auditable.
- **Bilingual parity:** Hindi and English inputs produce equivalent structured outcomes (E-extra: Hindi/English parity).
- **Demo-ready:** three-minute scripted demo, queries copy-pasteable, traces visible in LangSmith project UI.

## 5. Scope and explicit exclusions

**In scope:** specification, fixtures, schema, deterministic scheduler, LangGraph graph with three nodes, LangChain structured extraction, pgvector RAG, guardrails/handoff/opt-out, tests E01–E08 + extras, docs, demo script, evidence plan.

**Explicitly out of scope (Phase Zero/MVP):** real telephony provider, real payment processing, non-consenting calls, fine-tuning, Cassandra, Elasticsearch, Redis as booking authority, cloud deployment, browser speech I/O (Phase 7 only), production scheduling for real technicians, multi-tenant SaaS features.

## 6. Acceptance criteria

- E01–E08 each pass with DB assertions and trace evidence.
- Concurrency extra passes (one winner for conflicting slot).
- SQL query returns tomorrow's schedule grouped by technician; saved MongoDB document and human-handoff query are demonstrated.
- Two LangSmith traces (one success, one failure) exist in a real LangSmith project and are linked in docs/WORKLOG.md.
- Independent reviewer (G) confirms requirement traceability and no unverified claims.
- GO/NO-GO checkpoint passed before Phase 1 begins.

## 7. Phase-zero status

Documentation only. Implementation files are identified in docs/REPO_MAP.md but not created. Approval to start Phase 1 is captured in docs/GO_NO_GO.md.
