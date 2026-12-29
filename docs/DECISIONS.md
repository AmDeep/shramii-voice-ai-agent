# docs/DECISIONS.md — Architecture decision records (ADRs)

**Status:** Architecture decisions with implementation evidence in [WORKLOG.md](WORKLOG.md).
**Owner:** Role A — Architecture / project lead.
**Cross-links:** docs/TRD.md, docs/DESIGN.md, docs/PHASES.md, docs/GUARDRAILS.md.

## ADR-01: PostgreSQL vs MongoDB responsibilities

**Decision:** PostgreSQL (+pgvector) is the canonical booking truth and RAG store; MongoDB stores transcripts, extracted JSON, decisions.
**Why:** Booking correctness (scoring weight 30) needs ACID transactions and constraints (no double booking); pgvector avoids operating a separate vector store locally. Transcripts/decisions are unstructured LLM output — documents fit naturally.
**Rejected:** Splitting bookings across both stores (single source of truth violated); MongoDB for booking truth (no ACID scheduling constraints).

## ADR-02: No Cassandra, no Elasticsearch

**Decision:** Not used in MVP. Assignment explicitly defers them; they add operational cost with no scoring benefit.
**Rejected:** Adding either "for scale" — out of scope for a 3-technician, 10-visit demo.

## ADR-03: Optional Redis, not a booking authority

**Decision:** Redis may cache availability/countdown only; PostgreSQL authorizes every booking. Optional bounded hold (AVAILABLE→HELD→CONFIRMED) expires on authoritative DB time.
**Rejected:** Redis authorizing holds (violates "Redis cannot authorize a booking"); making hold mandatory in MVP.

## ADR-04: Text-first workflow, optional browser speech

**Decision:** Text simulation is sufficient per AUTH 7. Optional speech controls were added to the reviewer after text flow verification. Actual device recognition and playback remain unverified.
**Rejected:** Making speech a dependency of core tests.

## ADR-05: Synthetic data only

**Decision:** 10 booked visits, 3 technicians, 4 waitlist customers, 4 mock locations; JSONL examples bilingual; no real customers.
**Why:** Assignment mandate; privacy; reproducible tests.
**Rejected:** Any real address/phone/customer data.

## ADR-06: Typed LangGraph state, three nodes

**Decision:** One graph with Calling / Information / Scheduling nodes; LangChain structured Pydantic output; deterministic scheduler separated from LLM.
**Why:** Matches assignment exactly; explainable in a 20-minute review; scoring weights favor logic/workflow over agent count.
**Rejected:** One agent per intent (too many moving parts); pure-LLM scheduling (unverifiable).

## ADR-07: Transactional bookings with idempotency

**Decision:** Atomic claim/confirm/cancel in PostgreSQL transactions; `SELECT ... FOR UPDATE`; partial unique index preventing overlapping active bookings per technician; idempotency keys on mutations.
**Why:** Concurrency test (two simultaneous requests, one winner) must be deterministic and demonstrable.
**Rejected:** Application-level locking only (not safe under concurrency).

## ADR-08: LangSmith traces are real or absent

**Decision:** One genuine successful trace + one genuine failed trace via authorized LangSmith execution. Mock traces exist only as clearly labeled fixtures and are never called "genuine."
**Why:** Assignment requires actual traces; faking them is an unverifiable claim.
