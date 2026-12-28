# docs/TRD.md — Technical Requirements Document

**Status:** Planned. Not implemented.
**Owner:** Role A (architecture), with B (data), C (workflow), D (retrieval/guardrails).
**Cross-links:** docs/PRD.md, docs/DESIGN.md, docs/PHASES.md, docs/GUARDRAILS.md, docs/REPO_MAP.md.

## 1. Stack (compatible stable versions to verify at Phase 1)

| Layer | Choice | Version note |
|---|---|---|
| Language | Python | 3.11 or 3.12 (stable; LangGraph-compatible) |
| Demo API | FastAPI | thin wrapper only; no business logic in routes |
| Workflow | LangGraph | state graph, conditional edges, interrupt/human handoff |
| Prompts/structured output | LangChain | structured model output (Pydantic) |
| Vector/RAG | PostgreSQL + pgvector | synthetic FAQ/price embeddings |
| Booking store | PostgreSQL | ACID transactions, constraints |
| Transcript/decision store | MongoDB | documents, no schema enforcement by app |
| Tracing | LangSmith | one success + one failure real trace |
| Simulation | in-process text simulator | no telephony |
| Tests | pytest | unit, integration, e2e, concurrency |

Verify exact pinned versions at Phase 1; record in docs/WORKLOG.md. Do not add packages speculatively.

## 2. Graph state (typed)

File: `app/workflow/state.py` (planned).

```python
class GraphState(TypedDict, total=False):
    session_id: str
    channel: str                      # "call" | "text"
    turn: int
    customer_id: Optional[str]
    visit_id: Optional[str]
    appliance_problem: Optional[str]
    address_landmark: Optional[str]
    preferred_time: Optional[str]     # Asia/Kolkata, parsed by injectable clock
    lang: str                         # "hi" | "en" | "mixed"
    extracted: Optional[Extraction]   # LangChain structured output, validated
    call_response: Optional[CallResponse]  # 1/2/3/invalid/no_answer
    decision: Optional[Decision]      # scheduling recommendation + reason
    handoff: bool                     # human review required
    handoff_reason: Optional[str]
    opt_out: bool
    evidence_ids: List[str]           # RAG provenance
    abstained: bool                   # RAG insufficient evidence
    error: Optional[str]
```

Every field typed; extraction validated by Pydantic before any DB write.

## 3. Agents / nodes (planned files)

| Node | File | Responsibility |
|---|---|---|
| Calling Agent | `app/agents/calling_agent.py` | Simulated call; DTMF 1/2/3; record valid/invalid/no_answer outcomes; no booking mutation on invalid |
| Information Agent | `app/agents/information_agent.py` | Bilingual extraction of problem/landmark/time; structured JSON; corrections; ambiguity → clarify or handoff |
| Decision/Scheduling Agent | `app/agents/scheduling_agent.py` | Technician schedule, waitlist promotion, double-booking prevention, reason per recommendation, urgent/ambiguous handoff |

Routing: LangGraph conditional edges. Human handoff = graph interrupt persisted to MongoDB `decisions`.

## 4. APIs (planned, thin FastAPI)

File: `app/api/routes.py` + `app/api/main.py`.

- `POST /simulate/call` — text-simulated call with DTMF input; returns call response + state.
- `POST /information/extract` — bilingual input → validated structured JSON.
- `POST /schedule/decide` — scheduling decision + reason.
- `GET /schedule/tomorrow` — SQL-backed: tomorrow's schedule by technician.
- `POST /opt-out` — persist opt-out; suppresses further simulated contact.
- `GET /health` — DB connectivity checks.

All mutation endpoints idempotent via idempotency key.

## 5. Data models

### PostgreSQL (canonical booking truth)

Tables (planned `db/schema.sql`):

- `locations(id, name, area, timezone)` — Durgapur, Asansol, Raniganj, Andal (Paschim Bardhaman)
- `skills(id, name)` — appliance repair skills
- `technicians(id, name, location_id, skill_ids, active)`
- `customers(id, name, phone_synthetic, address_landmark, opt_out, created_at)`
- `visits(id, customer_id, technician_id, scheduled_at, status, hold_expires_at, idempotency_key)` — status: available | held | confirmed | cancelled | completed
- `call_responses(id, visit_id, dtmf, outcome, raw_input, recorded_at)` — outcome: confirmed/cancelled/reschedule/invalid/no_answer
- `waitlist(id, customer_id, location_id, skill_id, eligible, created_at)`
- `schedules(id, technician_id, visit_date, slot_start, slot_end, status)`
- `faqs(id, question, answer, embedding, evidence_url)` — pgvector
- `price_list(id, appliance, problem, price_band, currency, valid_from)` — bands only, no invented exact prices

Indexes: `visits(technician_id, scheduled_at)`, `visits(status)`, `waitlist(location_id, skill_id, eligible)`, `call_responses(visit_id)`, `faqs` embedding index (pgvector).

Constraint: unique active booking per technician per time slot (partial unique index on `visits` where status in ('held','confirmed')).

### MongoDB (documents)

Collections: `transcripts`, `extracted_json`, `decisions`, `opt_outs`. Each document stores source session id, timestamps, and redacted content only.

## 6. Concurrency and idempotency

- All booking mutations run in a single PostgreSQL transaction with `SELECT ... FOR UPDATE` on the technician slot.
- Idempotency key on every mutation; repeat same key → same result, no duplicate.
- Waitlist promotion atomic within the cancellation transaction.
- Hold expiry evaluated against authoritative database time (`now()`), never application clock.

## 7. Model / RAG policy

- RAG answers require retrieved evidence from pgvector; score threshold configurable.
- Insufficient evidence → `abstained=true`, explicit inability to answer, route to human handoff or safe reply. Never fabricate price.
- Burning smell: immediate safety guidance (switch off appliance, do not use, call technician) + urgent human handoff; no repair instructions.
- LangChain structured output validated by Pydantic; invalid model output treated as abstention/handoff, never coercion.

## 8. Observability

- LangSmith tracing on every graph run; traces redacted (no real phones/addresses).
- Minimal application logs; no raw prompts committed.
- Health endpoint checks PostgreSQL + MongoDB connectivity.

## 9. Environment / dependency plan

- `.env.example` names all variables without values (see root).
- Local PostgreSQL + MongoDB (Docker Compose or native install; inexpensive local setup).
- `MOCK_MODE=true` for offline development; real LangSmith traces require authorized API access and are never mocked as genuine.
- Python virtual environment; `requirements.txt` pinned at Phase 1.

## 10. Error and failure handling

| Failure | Behavior |
|---|---|
| DB unavailable | 503, no partial booking; transaction rolled back |
| LLM invalid output | abstain or handoff; never write unvalidated data |
| RAG no-hit | abstain + human routing option |
| Concurrency conflict | one transaction wins; other receives slot-unavailable with alternative |
| LangSmith unreachable | run continues locally; trace evidence gap recorded in WORKLOG |
