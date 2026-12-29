# AGENTS.md — Shramii Assignment (prototype development and verification)

**Mandatory reading order:** AGENTS.md → docs/PRD.md → docs/TRD.md → docs/DESIGN.md → docs/PHASES.md → docs/ACCEPTANCE_MATRIX.md → docs/GUARDRAILS.md → your role file under `.agents/roles/` → current code before editing.

## Purpose

This is the operator's manual for anyone (human or agent) working on this repository. It contains an implemented assignment prototype; recorded evidence and open gates are tracked in docs/WORKLOG.md and docs/ACCEPTANCE_MATRIX.md. Every change must trace to a requirement ID and an owner.

## Project invariants (never violated)

1. **Synthetic data only:** 10 booked visits for tomorrow, 3 technicians, 4 waiting-list customers; service area Paschim Bardhaman with Durgapur, Asansol, Raniganj, Andal as mock locations. No real addresses, phone numbers, or customer data.
2. **PostgreSQL is the canonical source of booking truth.** Model outputs are untrusted suggestions, never direct SQL or unrestricted actions.
3. **No Cassandra, no Elasticsearch, no cloud deployment, no Redis mandate in MVP.** Optional bounded hold and Redis cache deferred until core passes.
4. **Time zone Asia/Kolkata everywhere; injectable clock for tests.**
5. **No real telephony, payments, or non-consenting calls.** Text simulation is sufficient.
6. **No invented pricing, no model confidence guarantees, no medical/repair safety instructions.** Burning smell → immediate safety guidance + human escalation only.
7. **Secrets in environment variables only.** `.env.example` has no real keys. No credentials or raw prompts in commits.
8. **No unverified claims:** never claim 100% coverage, live calls, actual traces, execution, or deployment without evidence. Mock traces are never labeled genuine.

## Work ownership (mutually exclusive file ownership)

| Role | Id | Owns | Reads first |
|---|---|---|---|
| Architecture / project lead | A | interfaces, design, dependency graph, decisions (DECISIONS.md) | PRD, TRD, DESIGN, PHASES |
| Database / scheduling engineer | B | db schema, migrations, booking/waitlist transactions, concurrency | TRD, DESIGN, GUARDRAILS |
| Agent workflow engineer | C | LangGraph graph, calling/information/scheduling nodes, structured outputs | TRD, DESIGN, GUARDRAILS |
| Retrieval / guardrails engineer | D | FAQ/price RAG, abstention, urgent/opt-out/handoff | GUARDRAILS, TRD |
| QA / evaluation engineer | E | fixtures, E01–E08, concurrency, negative/mutation tests | EVALS, ACCEPTANCE_MATRIX, GUARDRAILS |
| Demo / documentation engineer | F | README, integration diagram, demo script, evidence | DEMO_SCRIPT, INTEGRATION |
| Independent reviewer | G | security, correctness, requirement traceability, no unverified claims | All docs, then diff |

- No simultaneous edits to the same file or database migration.
- A lead resolves cross-agent conflicts and confirms integration.
- Agents report changed files, exact tests/results, unverified behavior, blockers.

## Coding / testing / review rules

- Loop engineering: inspect → reproduce/define failing test → implement smallest correct change → run targeted tests → review → wider tests → update evidence.
- Deterministic scheduler logic first; LLM behavior separated from scheduling rules; never three expensive live calls when one step is deterministic.
- Concurrency tests: two simultaneous requests for the same technician/time; exactly one booking succeeds.
- Idempotency and safe retries required on every booking mutation.
- Pre-edit: read required documents, check assigned phase/file ownership and current git diff.
- Post-edit: formatting, lint, targeted tests, diff review.
- Pre-commit: local checks, secrets scan, no unrelated files, truthful test evidence.
- Pre-phase-exit: acceptance-matrix update, independent review, negative tests, worklog entry.
- Do not push, merge, publish, or sign in the applicant's name without authorization.

## Security / privacy

- Secrets via environment variables; `.env.example` documents names without values.
- Minimal logs; redacted LangSmith traces; no raw prompts or credentials committed.
- Opt-out (E08) suppresses all subsequent simulated outbound contact.
- RAG answers require retrieved evidence; insufficient evidence → abstain + appropriate routing.

## Phase gates

A phase is complete only when: its exit criteria in docs/PHASES.md pass, the acceptance matrix (docs/ACCEPTANCE_MATRIX.md) is updated, the independent reviewer (G) signs off, and docs/WORKLOG.md records tests actually executed. No unverified status changes.
