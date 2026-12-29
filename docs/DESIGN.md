# System architecture & design

> **Shramii · Engineering design** | Assignment prototype, synthetic data only. This document describes the implemented architecture and identifies remaining deployment and verification boundaries.

[Project quickstart](../README.md) · [Product requirements](PRD.md) · [Technical requirements](TRD.md) · [Integration design (one page)](INTEGRATION.md) · [Evidence](ACCEPTANCE_MATRIX.md)

## 1. Architecture at a glance

Shramii is a bilingual appointment assistant that separates conversation and information extraction from the authority to mutate a booking. Deterministic rules and database transactions decide whether an appointment is changed; neither Gemini nor a retrieved FAQ can authorize a booking.

```mermaid
flowchart TB
    subgraph Entry["Interaction layer — synthetic Hindi / English"]
        TEXT["Text input / simulated DTMF"]
        VOICE["Optional browser speech<br/>editable transcript; explicit Send"]
        UI["FastAPI reviewer workspace<br/>or CLI simulator"]
        TEXT --> UI
        VOICE --> UI
    end
    subgraph Workflow["LangGraph — typed GraphState"]
        CALL["Calling Agent<br/>record intent"]
        INFO["Information Agent<br/>extract, validate, guard"]
        SCHED["Scheduling Agent<br/>deterministic decisions"]
        OTHER["Clarify · grounded RAG<br/>opt-out · human handoff"]
        CALL --> INFO
        CALL --> SCHED
        INFO --> SCHED
        INFO --> OTHER
    end
    UI --> CALL
    UI --> INFO
    INFO -. "opt-in extraction" .-> MODEL["Gemini via LangChain<br/>Pydantic validation"]
    SCHED --> MEM["Mock mode<br/>in-memory scheduler"]
    SCHED --> PG["Live mode<br/>PostgreSQL transactions"]
    INFO --> KB["FAQ and price evidence<br/>JSON fixtures / pgvector"]
    Workflow --> OUT["Decision, evidence IDs,<br/>explicit handoff or clarification"]
    Workflow -. "live audit" .-> MONGO[("MongoDB")]
    Workflow -. "explicit trace gate" .-> TRACE["LangSmith"]
    classDef entry fill:#eef4ff,stroke:#315cba,color:#152748
    classDef agent fill:#e8f7f2,stroke:#197b65,color:#15382c
    classDef storage fill:#fff3de,stroke:#b87a19,color:#51360d
    class TEXT,VOICE,UI entry
    class CALL,INFO,SCHED,OTHER agent
    class MEM,PG,KB,MONGO,TRACE,MODEL storage
```

Arrows across mock and live storage are **alternative execution paths**, not simultaneous writes.

| Layer | Implementation | Responsibility |
|---|---|---|
| Presentation | [Reviewer API](../app/ui/reviewer.py), [static UI](../app/ui/static/index.html), [simulator](../app/ui/simulator.py) | Local synthetic conversation, keypad actions, observed graph activity, scenario panel; optional browser voice transcript |
| Orchestration | [LangGraph](../app/workflow/graph.py), [typed state](../app/workflow/state.py) | Route each turn, execute the three principal agents and terminal branches |
| Extraction | [Information Agent](../app/agents/information_agent.py), [schemas](../app/schemas/extraction.py) | Hindi/English fields, deterministic fallback, opt-in Gemini extraction and validation |
| Business rules | [Scheduling Agent](../app/agents/scheduling_agent.py), [booking service](../app/services/booking.py), [time resolver](../app/services/reschedule.py) | Explicit slot identity and ownership, conservative time resolution, deterministic booking policy |
| Persistence | [PostgreSQL](../db/postgres.py), [MongoDB](../db/mongo.py) | Canonical transactional booking state; separate transcript/extraction/decision evidence |
| Knowledge | [Retrieval](../app/services/retrieval.py), [FAQ](../knowledge/faq.json), [price list](../knowledge/price_list.json) | Source-backed answers or price bands, not invented quotations |
| Observability | [Live verifier](../app/ui/verify_live.py), [Gemini verifier](../app/ui/verify_gemini.py) | Explicit provider and trace gates; authentic verification evidence separate from mock activity |

## 2. Execution paths and state

The graph uses three principal agents plus helper/terminal nodes. A text message starts at Information Agent; a call starts at Calling Agent. Invalid or unanswered calls end without changing a booking. Calling Agent records the simulated outcome, rather than directly confirming the reservation.

```mermaid
flowchart TD
    BEGIN([New turn]) --> CH{Input channel}
    CH -->|Call| CA[Calling Agent]
    CH -->|Text| IA[Information Agent]
    CA -->|1 confirm / 3 reschedule| IA
    CA -->|2 cancel| SA[Scheduling Agent]
    CA -->|Invalid / no answer| END([End without mutation])
    IA -->|Validated scheduling request| SA
    IA -->|Preview only| END
    IA -->|One missing field| CL[Clarify]
    IA -->|FAQ / price| RAG[Grounded answer or abstain]
    IA -->|Opt-out| OPT[Suppress further simulated contact]
    IA -->|Urgent / unresolved| HR[Human handoff reason]
    SA -->|Success| DONE([Decision returned])
    SA -->|Unavailable / unable to safely proceed| HR
    CL --> END
    RAG --> END
    OPT --> END
    HR --> END
```

FAQ and opt-out handling may be resolved directly within Information Agent and use a terminal pass-through; the diagram is a logical route map, not a promise that every turn executes the same node sequence. A handoff is a recorded decision for a human coordinator, not a deployed live alert or resumable LangGraph interrupt.

### Booking sequence — safe replay

```mermaid
sequenceDiagram
    autonumber
    participant U as Synthetic customer / operator
    participant W as Reviewer / API
    participant G as Graph and agents
    participant P as PostgreSQL (live)
    participant M as MongoDB (live)
    U->>W: Explicit confirm / reschedule + intended slot
    W->>G: Typed turn and stable request key
    G->>G: Validate fields, ownership context and time
    G->>P: Transaction with request identity
    P->>P: Lock technician, check active slot and request ledger
    alt Valid request and available slot
        P->>P: Commit booking + original result
        P-->>G: Confirmed result
    else Busy / mismatched request
        P-->>G: Rejection or recorded failure
    end
    G->>M: Persist synthetic transcript, extraction, decision
    G-->>W: Decision + reason and observed outcome
    W-->>U: Confirmed outcome or clarification / handoff
    Note over G,P: Same key + same arguments replays original result
```

In mock mode, the reviewer exercises the in-memory scheduler and does not open hosted connections. In live mode, booking and request-result writes share a PostgreSQL transaction; MongoDB evidence is separate audit storage, not part of a distributed booking transaction.

### Slot lifecycle

```mermaid
stateDiagram-v2
    [*] --> Available
    Available --> Held: Explicit bounded hold
    Available --> Confirmed: Explicit direct claim
    Held --> Confirmed: Match owner + hold ID before expiry
    Held --> Available: Logical release after expiry
    Confirmed --> Available: Cancellation or successful reschedule
    Confirmed --> Confirmed: Rejected reschedule retains original slot
    Available --> Confirmed: Eligible waitlist refill if applicable
```

The diagram is a **logical slot-availability model**. PostgreSQL stores individual visit rows; cancelled visits remain historical records. Expired holds are released when encountered by transactional booking logic, not by a guaranteed independent background timer. The partial unique index `visits_no_overlap_active` protects one **exact technician/timestamp** among held or confirmed rows; general variable-duration interval overlap is outside this prototype.

## 3. Storage boundaries and data model

```mermaid
erDiagram
    LOCATIONS ||--o{ TECHNICIANS : serves
    TECHNICIANS ||--o{ TECHNICIAN_SKILLS : has
    SKILLS ||--o{ TECHNICIAN_SKILLS : qualifies
    CUSTOMERS ||--o{ VISITS : books
    TECHNICIANS ||--o{ VISITS : assigned
    VISITS o|--o{ CALL_RESPONSES : records
    CUSTOMERS ||--o{ WAITLIST : joins
    LOCATIONS ||--o{ WAITLIST : service_area
    SKILLS ||--o{ WAITLIST : required_skill
    TECHNICIANS ||--o{ SCHEDULES : defines
```

The remaining tables are `booking_requests` (request key, operation, arguments, original result), `faqs`, `price_list` and `rag_documents` (source ID, bilingual variant, kind, evidence, vector). See [schema.sql](../db/schema.sql). The verified tomorrow schedule is derived from confirmed visit rows; separate schedule-table write coverage was not established.

| Store | Records | Authority |
|---|---|---|
| PostgreSQL | Locations, technicians, skills, customers, visits, booking requests, call responses, waitlist, schedule schema, FAQ/price evidence | Booking truth and persisted opt-out; relational constraints enforce exact-slot uniqueness |
| MongoDB | `transcripts`, `extracted_json` when present, `decisions` | Audit and review by session ID; never an independent booking authority |
| JSON fixtures | Synthetic FAQ, price and bilingual training examples | Mock retrieval and reproducibility |
| LangSmith | Explicitly enabled trace trees with hidden inputs/outputs | Troubleshooting evidence, not booking state |

Live retrieval uses seeded bilingual evidence and deterministic 384-dimensional term vectors in pgvector. Lexical FAQ support and explicit appliance/symptom matching remain required. It does not use a hosted embedding model, and a plausible but unsupported price is not returned.

## 4. API contracts & integration

FastAPI provides these thin interfaces; open `/docs` on the local running server for exact request schemas.

| Method | Endpoint | Contract |
|---|---|---|
| POST | `/call/record` | Record simulated keypad outcome; not an independent scheduling action |
| POST | `/booking/claim` | Explicit technician, customer, slot and idempotency key; optional hold |
| POST | `/booking/confirm` | Match exact existing hold ID, customer and slot |
| POST | `/booking/cancel` | Check ownership and optional visit identity; eligible refill may occur |
| POST | `/booking/reschedule` | Match original visit, explicit new aware timestamp, customer and operation key; preserve original if target unavailable |
| GET | `/schedule/tomorrow` | Tomorrow’s visit rows (all statuses), ordered by technician/time; optional technician filter |
| POST | `/opt-out` | Record contact suppression |
| GET | `/health` | Mode/health indication |
| GET/POST/DELETE | `/demo/*` | Mock-only sessions, turns, scenario panel and reset |

The reviewer protects synthetic sessions from duplicate or stale requests with request IDs and revisions, and preview cannot mutate a booking. Bind the demo to `127.0.0.1`; production authentication, rate limits and external telephony deployment are not established by this assignment.

## 5. Tradeoffs and failure handling

| Decision | Rationale |
|---|---|
| PostgreSQL + pgvector | ACID booking ownership and compact retrieval without a second vector service |
| MongoDB for audit evidence | Flexible structured per-session evidence, not accidental dual ownership |
| LangGraph and deterministic scheduler | Explicit routing, inspectable errors and reproducible tests without letting the model write bookings |
| Optional Gemini, mock by default | Reproducible reviewer path; provider calls are separate, guarded and deliberately opt-in |
| Text-first simulator | Meets assignment; speech is optional and browser-dependent, not a telephony integration |
| No Redis/Elasticsearch/Cassandra | No operational requirement for an additional authoritative store; production scaling is not measured |

| Failure | Safe behavior |
|---|---|
| Competing booking or occupied reschedule | Reject conflicting mutation; keep original confirmed booking when reschedule loses |
| Stale or mismatched hold | Reject confirmation using incorrect/expired hold identity |
| Request replay or key reuse | Replay recorded identical result; reject changed arguments/operation under the same key |
| Ambiguous time / invalid extraction | Ask a targeted question or handoff; do not invent missing fields |
| Burning-smell or other urgent safety case | Human escalation reason; do not give unsafe repair instructions or mutate booking |
| Missing FAQ/price evidence | Abstain or handoff; return source IDs only for supported answers |
| Opt-out | Suppress further simulated outbound contact |
| External DB/provider/trace failure | No false success claim; report failure and distinguish independently recorded evidence from unverified activity |

## 6. Verification and remaining boundaries

The latest **recorded** result is 276 offline unit/integration tests passed on Windows locally and in hosted CI, and all eight E01–E08 simulation scenarios passed. The technician calendar was verified in an isolated localhost browser at desktop and mobile sizes. Browser regression verified desktop/mobile and simulated speech/permission-denial fallback; physical audio input and playback remain unverified. Previous checkpoints separately verified 11 hosted concurrency tests, disposable Neon schema mutations, Atlas read-back, live pgvector retrieval, two synthetic bilingual Gemini extractions and two real redacted LangSmith traces. See [WORKLOG](WORKLOG.md) and the [acceptance matrix](ACCEPTANCE_MATRIX.md) for checkpoint-specific caveats; those results were not all rerun together on the latest reviewer change.

**Not established:** real telephony, production deployment, distributed exactly-once delivery, live speech quality, variable-duration overlap detection, benchmark-level performance, resolution of the historical inherited-environment conflicts, or final independent release sign-off (fresh isolated Windows dependencies passed on 29 December). All data used in reviewer scenarios and hosted verification are synthetic.


> **29 Dec release update:** [#1 / PR #10](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/pull/10) was merged after 17 failure/success regressions and actual localhost review passed. A failed/unconfirmed opt-out blocks contact pending staff review without claiming persistence; the pending hold is process-local, not a durable database write or restart guarantee. Fresh real database audit evidence remains open under [#4](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/issues/4).
