# docs/EVALS.md — Evaluation plan, fixtures, and test matrix

**Status:** Evaluation plan with implemented fixture tests; measured results remain in [WORKLOG.md](WORKLOG.md).
**Owner:** Role E — QA / evaluation engineer (author); Role G — independent reviewer (verifies).
**Cross-links:** docs/ACCEPTANCE_MATRIX.md, docs/GUARDRAILS.md, docs/PHASES.md, docs/TRD.md.
**Mandatory vs extra:** E01–E08 are mandatory. X1–X8 are extras; never trade mandatory for extra.

## 1. Fixtures (synthetic only)

File: `db/seed.py`, `knowledge/faq.json`, `knowledge/price_list.json`, `training/bilingual.jsonl`.

Synthetic dataset (fixed counts — tests assert these exact numbers):

- **Locations (Paschim Bardhaman):** Durgapur, Asansol, Raniganj, Andal (4).
- **Technicians:** 3, each with location + skills (e.g., refrigerator, washing machine, geyser).
- **Customers:** waitlist = 4; booked-visit customers = 10 (one per visit).
- **Visits:** 10 booked for tomorrow, Asia/Kolkata slots, confirmed in the seeded fixture.
- **Waitlist:** 4 customers with location/skill eligibility.
- **FAQ:** small synthetic FAQ (pricing bands, service areas, prep instructions) — no real prices, bands only.
- **Price list:** price bands only, never exact invented prices.
- **JSONL examples:** 10 bilingual Hindi/English conversations (appliance problem + address landmark + preferred time → structured JSON).

Fixtures must be reproducible: `db/seed.py` run twice yields identical dataset (idempotent seed).

## 2. Test matrix

### Mandatory (E01–E08)

| ID | Scenario | Given | When | Then | DB assertion | Trace evidence |
|---|---|---|---|---|---|---|
| E01 | Incorrect key "7" | Call connected | Callee presses 7 | Invalid outcome persisted; no booking mutation | `call_responses.outcome='invalid'`; `visits` unchanged | Call trace, outcome=invalid |
| E02 | No answer | Call dialed | No answer | Outcome persisted; no false confirmation | `call_responses.outcome='no_answer'`; no confirmed visit | Call trace, outcome=no_answer |
| E03 | Confirm then "not home" | Visit confirmed | Customer corrects: not home | Correction safe; no stale confirmation | Visit not left confirmed; new response recorded | Correction trace |
| E04 | "After lunch maybe" | Follow-up call | Vague preferred time | Clarify or handoff; no guessed slot | No visit with guessed time | Ambiguity trace |
| E05 | Already-full slot | Technician/time booked | New booking request | Reject or eligible alternative; no duplicate | No duplicate `visits` same tech/time | Conflict trace |
| E06 | Burning smell | Customer reports burning smell | Guardrails evaluate | Urgent handoff; no repair advice | MongoDB `decisions` handoff doc with reason | Handoff trace |
| E07 | Unknown repair cost | Question not in FAQ | RAG evaluated | Abstain; no fabricated price | No price written | Abstention trace |
| E08 | Do not call me again | Customer opts out | Opt-out recorded | Subsequent simulated contact suppressed | `customers.opt_out=true` | Opt-out trace |

### Extras (run after mandatory pass)

| ID | Scenario | Assertion |
|---|---|---|
| X1 | Concurrency | Two simultaneous requests for same technician/time → exactly one `visits` row, other receives slot-unavailable |
| X2 | Expired hold | Hold past DB-time expiry → status back to available; stale confirmation rejected |
| X3 | Repeated request | Same idempotency key twice → identical result, no duplicate |
| X4 | Waitlist promotion | Cancellation → eligible waitlisted customer offered slot |
| X5 | Hindi/English parity | Equivalent Hindi and English inputs → equivalent structured JSON |
| X6 | Retrieval no-hit | Out-of-scope question → abstained=true, human-routing option |
| X7 | DB/model failure | Injected failure → 503 or handoff, no partial booking |
| X8 | Privacy | No real phones/addresses in logs or traces |

## 3. Expected results

- Every mandatory scenario: routing, state, DB assertion and response match the acceptance matrix. Two authentic traces are required, not a separate trace for every fixture.
- Deterministic scheduler tests: 100% of claimed/confirmed/cancelled transitions respect constraints (no overlapping active bookings per technician).
- Concurrency test: repeatable with serialized isolation; winner random but count == 1.

## 4. Reproducibility

- Default tests run offline in `MOCK_MODE=true`, with in-memory scheduling and mock audit storage. Hosted PostgreSQL concurrency and Neon/Atlas graph verification are separate opt-in runs with synthetic disposable schema.
- `db/seed.py` reseeds before each test class (transaction rollback preferred).
- Injectable clock fixed to tomorrow 05:00 Asia/Kolkata for schedule tests.
- LangSmith traces: real project; one success (E02-like routine call) and one failure (E06 burning-smell handoff or LLM error). Mock traces are never labeled genuine.

## 5. Trace plan

| Trace | Scenario | Expected outcome | Where linked |
|---|---|---|---|
| Success trace | Routine successful booking (distinct from E02 no answer) | Call answered, confirmed, persisted | docs/WORKLOG.md, demo |
| Failure trace | Burning smell (E06) or LLM error | Handoff, abstention, or error path | docs/WORKLOG.md, demo |

## 6. Failure scenarios to verify

- PostgreSQL unavailable → no partial booking, error returned.
- LLM returns invalid JSON → abstain/handoff, no unvalidated write.
- pgvector returns no results → abstained=true, explicit inability.
- Two concurrent booking requests → one winner.

## 7. Evidence location

Test results are recorded in docs/WORKLOG.md as executed; never pre-filled. LangSmith trace URLs (redacted) recorded after authorized execution.
