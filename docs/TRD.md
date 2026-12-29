# Technical requirements | Shramii Voice AI Agent

> **Scope:** As-built assignment architecture, interface contracts and verification boundaries
> **Runtime:** Python 3.13.17 (recorded verification environment)
> **Status:** Implemented prototype with recorded offline and selected hosted verification; final release sign-off pending

[Product requirements](PRD.md) · [Architecture diagrams](DESIGN.md) · [Acceptance matrix](ACCEPTANCE_MATRIX.md) · [Evidence log](WORKLOG.md)

## Contents

1. [Technology stack](#1-technology-stack)
2. [Runtime modes and trust boundaries](#2-runtime-modes-and-trust-boundaries)
3. [Agent workflow and data contracts](#3-agent-workflow-and-data-contracts)
4. [HTTP interfaces](#4-http-interfaces)
5. [Persistence model](#5-persistence-model)
6. [Booking invariants and transactions](#6-booking-invariants-and-transactions)
7. [Retrieval and model safety](#7-retrieval-and-model-safety)
8. [Observability, privacy and failures](#8-observability-privacy-and-failures)
9. [Verification and release limitations](#9-verification-and-release-limitations)

## 1. Technology stack

The exact direct dependencies are in [requirements.txt](../requirements.txt), verified in the recorded Python 3.13.17 environment. Fresh isolated Windows installation and `pip check` also passed on 29 December; this is not a claim of a locked transitive dependency set.

| Layer | Implementation | Recorded direct version / technology |
| --- | --- | --- |
| Language | Python with zone-aware datetimes | Python 3.13.17; tzdata 2025.3 |
| HTTP and local reviewer | FastAPI, Uvicorn, HTML/CSS/JavaScript | 0.135.3 / 0.43.0 |
| Workflow | LangGraph StateGraph | 1.3.6 |
| Extraction and prompting | LangChain, Google Gemini integration | 1.7.1 / 4.6.1 |
| Structured contracts | Pydantic | 2.12.5 |
| Booking and retrieval | PostgreSQL via psycopg2-binary; pgvector | Driver 2.9.11 |
| Audit documents | MongoDB via PyMongo | 4.16.0 |
| Observability | LangSmith SDK | 0.18.3 |
| Configuration | Environment loading with python-dotenv | 1.2.1 |
| Automated verification | pytest; Chromium browser script | pytest 9.1.1 |

For the prototype, PostgreSQL is the transaction and retrieval authority, while MongoDB records flexible audit documents. Keeping pgvector in the existing relational service avoids operating a second vector store. Redis is not a scheduling authority or dependency.

## 2. Runtime modes and trust boundaries

| Mode | Storage | Extraction | External calls |
| --- | --- | --- | --- |
| Offline reviewer / CLI | In-memory scheduler and JSON evidence fixtures | Deterministic bilingual parser | No model, trace or hosted DB calls when explicit offline settings are used |
| Hosted DB verifier | Dedicated disposable PostgreSQL schema, synthetic Atlas audit documents | Deterministic extraction | PostgreSQL + MongoDB only unless a model or trace gate is explicitly enabled |
| Model verifier | Bounded synthetic Hindi/English fixture inputs | LangChain structured Gemini output | Optional model calls after verified Free Tier/quota attestation |
| Trace verifier | Synthetic graph run with hosted storage | Model disabled for the stored booking/handoff traces | Scoped LangSmith ingestion, read-back and separately authorised sharing |

The browser reviewer routes are mock-only. Use localhost, synthetic inputs and explicit flags for the local walkthrough. The same graph's stage updates drive its Agent Activity display; the frontend does not invent booking results. Optional speech transcribes into an editable text box. It does not directly submit booking requests or simulate keypad confirmation.

```mermaid
flowchart LR
    A["Text / keypad / optional speech"] --> B["Reviewer or API"]
    B --> C["LangGraph state and validation"]
    C --> D["Deterministic booking service"]
    C --> E["Grounded retrieval / handoff"]
    D --> F["Mock scheduler OR PostgreSQL"]
    E --> G["JSON fixtures OR pgvector"]
    C --> H["MongoDB audit in live graph runs"]
    C -. "Scoped, redacted evidence" .-> I["LangSmith"]
```

Configuration is loaded by [app/config.py](../app/config.py). Environment variables take precedence over repository-local `.env` entries; modern LangSmith settings are preferred within each source, with legacy aliases supported. No real keys belong in the repository. See [.env.example](../.env.example) for recognized names.

## 3. Agent workflow and data contracts

Implementation: [app/workflow/graph.py](../app/workflow/graph.py), [state.py](../app/workflow/state.py) and [routing.py](../app/workflow/routing.py).

| Principal agent | File | Responsibility |
| --- | --- | --- |
| Calling | [calling_agent.py](../app/agents/calling_agent.py) | Simulated call outcome; keypad 1/2/3, invalid/no-answer; call logging and routing |
| Information | [information_agent.py](../app/agents/information_agent.py) | Hindi/English extraction, corrections, missing fields, FAQ/price, opt-out and safety signals |
| Decision / Scheduling | [scheduling_agent.py](../app/agents/scheduling_agent.py) and hosted adapter in graph.py | Apply deterministic booking rules, claim/cancel/reschedule and supply a decision/reason |

Four auxiliary nodes handle retrieval, opt-out, clarification and human handoff. Text enters Information; a call enters Calling. Information routes to scheduling only with sufficiently validated context, or terminates for preview, clarification, safety handoff, retrieval or opt-out. Invalid and no-answer call outcomes terminate without booking mutation.

The typed graph contract is a `TypedDict` that includes:

| State group | Fields |
| --- | --- |
| Context | session_id, channel, turn, customer_id, visit_id, requested_at |
| Extraction | appliance_problem, address_landmark, preferred_time, lang, extracted |
| Scheduling | technician_id, scheduled_at, new_scheduled_at, location_id, skill_id, idempotency_key, hold_minutes |
| Multi-turn input | known_details, known_day, known_preferred_at, preferred_at, preview_only, voice_input |
| Outcome | decision, call_response, handoff, handoff_reason, opt_out, abstained, evidence_ids |
| Evidence | booking mutation indicator, MongoDB document IDs, persistence-error indicator |

The `Extraction` contract in [app/schemas/extraction.py](../app/schemas/extraction.py) requires nonempty appliance fault, landmark and raw preferred-time strings, plus language `hi`, `en` or `mixed`. Pydantic validation catches malformed extraction output. The deterministic resolver in [reschedule.py](../app/services/reschedule.py) interprets dates/times and retains the reference `requested_at` for relative-date retries. It rejects uncertainty rather than selecting a guessed time.

The reviewer keeps recognised context across turns; preview ends before booking mutation. An urgent handoff is represented as a terminal graph state plus a decision document when live audit persistence succeeds. The prototype does not run a production human ticket queue or resume a distributed LangGraph interrupt.

## 4. HTTP interfaces

The implemented routes are in [app/api/main.py](../app/api/main.py); transport adapters and scheduling calls live in [routes.py](../app/api/routes.py). Inspect the running server's OpenAPI via `/docs` or `/openapi.json`.

### Booking and system APIs

| Method | Path | Required behavior |
| --- | --- | --- |
| POST | `/call/record` | Record simulated call outcome; this audit operation is distinct from a booking mutation |
| POST | `/booking/claim` | Claim or hold specified technician/time for a customer using a request key |
| POST | `/booking/confirm` | Confirm a hold using the owner and original hold visit ID |
| POST | `/booking/cancel` | Cancel an owned active booking; optional visit and skill IDs support identity/refill |
| POST | `/booking/reschedule` | Atomically move an owned confirmed visit to a different timezone-aware target; preserve the old visit when target is blocked |
| GET | `/schedule/tomorrow` | Read tomorrow's visits, optionally filtered by technician, in Asia/Kolkata |
| POST | `/opt-out` | Record simulated-contact opt-out |
| GET | `/health` | Report mock mode or live PostgreSQL/MongoDB connectivity status |

The four booking mutations have explicit idempotency keys. The claim/confirm/cancel routes accept ISO timestamps; reschedule validates aware datetime inputs. A returned business-rule failure (`ok: false`) is distinct from HTTP validation or connection errors. The live schedule route reads the canonical visits table; mock route reporting is not a persistent database view.

### Local reviewer APIs

| Method | Path | Function |
| --- | --- | --- |
| GET | `/` | Mock-only reviewer workspace |
| GET | `/demo/assets/{filename}` | Allowlisted local CSS/JavaScript assets |
| POST | `/demo/sessions` | Create isolated synthetic session (201) |
| POST | `/demo/sessions/{session_id}/turns` | Apply a turn with request ID and revision |
| DELETE | `/demo/sessions/{session_id}` | Discard session and mock opt-out state (204) |
| GET | `/demo/scenarios` | List mandatory scenarios |
| POST | `/demo/scenarios/{scenario_id}` | Run one independent scenario and assertions |

Reviewer sessions replay identical request IDs, reject changed input or stale revisions with 409, and retire the session if execution fails after a possible mutation. Session count, inactivity expiry and turn limits bound this prototype's local in-memory resources. Do not expose the service publicly: production authentication and authorisation are not provided.

## 5. Persistence model

### PostgreSQL

The source of truth is [db/schema.sql](../db/schema.sql) and [db/postgres.py](../db/postgres.py).

| Relation | Purpose |
| --- | --- |
| locations, skills | Synthetic service geography and repair skills |
| technicians, technician_skills | Active technicians and normalized skill assignments |
| customers | Synthetic identity and persistent opt-out |
| visits | Authoritative customer/technician/time/status; hold expiry and decision reason |
| booking_requests | New request key, operation, JSON arguments and committed JSON result; independent of visit lifecycle |
| call_responses | Simulated keypad outcome, optional request-key replay protection |
| waitlist | Location/skill eligibility and deterministic creation-time ordering |
| rag_documents | Approved source ID/variant, kind, JSON evidence and 384-dimensional pgvector term vectors |
| faqs, price_list, schedules | Declared supporting schema. Canonical retrieval uses rag_documents; schedule API reads visits |

Core relational relationships:

```mermaid
erDiagram
    LOCATIONS ||--o{ TECHNICIANS : contains
    TECHNICIANS ||--o{ TECHNICIAN_SKILLS : has
    SKILLS ||--o{ TECHNICIAN_SKILLS : identifies
    CUSTOMERS ||--o{ VISITS : owns
    TECHNICIANS ||--o{ VISITS : assigned
    VISITS ||--o{ CALL_RESPONSES : records
    CUSTOMERS ||--o{ WAITLIST : joins
    LOCATIONS ||--o{ WAITLIST : limits
    SKILLS ||--o{ WAITLIST : matches
```

A partial unique index on `visits(technician_id, scheduled_at)` restricts active `held` and `confirmed` rows to one per exact technician/time slot. This protects the assignment's discrete slot model, not arbitrary overlapping appointment durations. Supporting indexes accelerate technician/time, customer/status, waiting-list and call-history lookups.

Live verification uses isolated disposable schemas, does not clear unrelated database content, and verifies the seeded ten-visit schedule. Normal live API startup requires an explicitly authorised dedicated schema and provisioning. The dedicated schedules-table writer is not verified.

### MongoDB

[db/mongo.py](../db/mongo.py) provides document storage with a local mock. In live graph runs, [graph.py](../app/workflow/graph.py) writes these collections:

| Collection | Data |
| --- | --- |
| transcripts | Synthetic session ID, timestamp, channel, message or call outcome |
| extracted_json | Session ID, timestamp and validated structured extraction, when present |
| decisions | Session ID, timestamp, handoff flag/reason, decision payload and evidence IDs |

PostgreSQL persists the live opt-out flag. A separate MongoDB opt-out document is not demonstrated. PostgreSQL booking commits and MongoDB audit writes are not one distributed atomic transaction; persistence gaps are recorded in graph state and should be reconciled in a production design. No real customer transcript is allowed in this assignment.

## 6. Booking invariants and transactions

Implementation: [app/services/booking.py](../app/services/booking.py) (offline) and [db/postgres.py](../db/postgres.py) (live).

1. Acquire the request-key reservation and perform the booking operation in one PostgreSQL transaction. Matching operation/arguments replay the existing committed outcome; a mismatched key is rejected.
2. Serialize writes through a lock on the active technician row, including claims for empty slots; lock an existing active visit when present.
3. Use the partial unique index as a final safeguard against competing claims. An unavailable exact slot returns a reason; it is not overwritten.
4. A hold lasts 1–60 minutes in the hosted implementation. Expiry uses database time, with expired holds released on the relevant operation. Confirmation requires owner and hold identity and rejects stale confirmation.
5. Cancellation requires ownership; if a skill is provided, a refill candidate is chosen by eligibility, location, skill, opt-out and ordering by creation time then ID. Locking prevents the same waitlist row from being concurrently consumed.
6. A reschedule requires the current confirmed visit ID and owner, and a different future target within 08:00–20:00 Asia/Kolkata. The new booking, previous cancellation, optional eligible refill and recorded result are handled in one transaction. A failed target does not replace the original confirmed visit.
7. Retrying a recorded request yields its original result, not a fresh snapshot of current booking status. Inspect the schedule to determine current state. Old pre-ledger keys that were overwritten cannot be reconstructed.

```mermaid
stateDiagram-v2
    [*] --> Available
    Available --> Held: claim with expiry
    Available --> Confirmed: direct claim
    Held --> Confirmed: correct owner and hold ID
    Held --> Available: expiry checked
    Held --> Cancelled: authorised cancel
    Confirmed --> Cancelled: cancel or successful move
    Confirmed --> Confirmed: blocked reschedule (original retained)
    Cancelled --> [*]
```

A reschedule creates a new confirmed visit and marks the previous visit cancelled, rather than changing a slot in-place. The diagram describes the tested booking model; completed is a declared status, not proof of a real completed repair flow.

The local scheduler uses an injectable clock and isolated state for deterministic tests. Neither the in-memory scheduler nor its simulated state is proof of cross-process database isolation; the separate Neon concurrency checks provide that evidence.

## 7. Retrieval and model safety

Curated synthetic sources: [FAQ](../knowledge/faq.json), [price list](../knowledge/price_list.json), and [bilingual examples](../training/bilingual.jsonl).

- **Offline:** lexical matching over JSON fixtures.
- **Live:** approved evidence variants in `rag_documents`, ranked by pgvector cosine similarity using stable 384-dimensional hashed binary term vectors. These are deterministic lexical vectors, not learned neural embeddings.
- **Grounding:** FAQ lexical validation and explicit appliance/symptom price checks remain required after ranking. Price answers report documented bands and evidence IDs; ties, missing evidence, unsupported costs and insufficient matches result in abstention.
- **Safety:** classify supported urgent signals, return limited safety guidance and handoff instead of routine scheduling or DIY instructions. Safety detection is bounded to implemented patterns, not a general emergency classifier.
- **Model:** Gemini is an optional structured extraction implementation, not a scheduling authority. The provider branch is separate from the default mock reviewer and requires explicit configuration. Invalid or unavailable output is handled safely rather than turned into an unvalidated write. The recorded bilingual verification checks bounded lexical equivalence for supplied fixture fields, not general accuracy.

See [retrieval.py](../app/services/retrieval.py), [guardrails.py](../app/services/guardrails.py), and [llm adapter](../app/llm/adapter.py).

## 8. Observability, privacy and failures

LangSmith evidence is from actual hosted graph runs with scoped tracing. The existing public [booking](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r) and [urgent-handoff](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r) traces were read back while signed out; the stored span trees had empty inputs/outputs according to the worklog. The urgent trace represents a safe unsuccessful/handoff booking path, not an invented provider error. Reuse those traces rather than resend them.

| Failure condition | Expected system response / limitation |
| --- | --- |
| Database connection unavailable in live API | HTTP 503 for handled connection errors; no silent fallback to mock booking authority |
| Active slot conflict | Explicit refusal; no duplicate active technician/time row |
| Timeout or changed/repeated request | Safe replay of committed request when key and arguments match; changed arguments rejected |
| Missing/ambiguous time | Clarification or human review, not guessed scheduling |
| Provider error/invalid extraction | Safe error/abstention/handoff; no model-generated SQL |
| No trusted FAQ/price match | Evidence-grounded abstention; no unsupported quote |
| Audit write fails after SQL commit | Graph records a document-persistence gap; no cross-store atomicity claim |
| LangSmith not available | Evidence unavailable; do not manufacture traces. Retry original read-back only where appropriate |
| Browser permission denied or speech unsupported | Keep text usable; no automatic transcription submission |

The prototype limits itself to synthetic inputs. Environment-only secrets, local server binding, optional consent-driven external verification, separate mock/live modes and redacted traces reduce exposure. Browser speech recognition may send audio to the browser's provider; Shramii receives only submitted text and stores no recordings. Optional playback uses an available browser-reported local voice. Real-device voice and production security are separate validation tasks.

The live API is a demonstration surface: identity fields are supplied by the caller and checked by booking logic, not authenticated customer identities. Production use would require authentication, authorization, secure secrets, data retention/deletion, request limits, monitoring, consistent audit reconciliation and consent management.

## 9. Verification and release limitations

Run the offline commands from the repository root with the flags shown in [README](../README.md). The [evaluation plan](EVALS.md), [acceptance matrix](ACCEPTANCE_MATRIX.md), [demo script](DEMO_SCRIPT.md) and [worklog](WORKLOG.md) contain detailed checks, reproducible queries and evidence.

| Verification | Last recorded result | Boundary |
| --- | --- | --- |
| Final offline Python suite | 276 passed locally and hosted | Exact stage containing #1/#2/#3/#6/#9; hosted DB tests excluded |
| CLI simulator | E01–E08 passed | Shared synthetic scenario fixtures |
| Live PostgreSQL concurrency | 11 passed in prior isolated Neon run | Separate from later reviewer changes |
| Live PostgreSQL and MongoDB | Booking, handoff, retrieval, opt-out, schedules and read-back passed | Synthetic hosted fixture, not production |
| Browser reviewer | Desktop/mobile, DTMF, reset, simulated speech, permission-denial/fallback checks passed | No physical microphone/audio claim |
| Bilingual Gemini | Two final fixture extractions passed | Bounded Free Tier verification |
| LangSmith | Two original trace roots and 17 stored redacted spans verified | Reuse existing reviewer links |

Verification limits: the old inherited environment had documented dependency conflicts, but a fresh isolated Windows setup passed `pip check`, 141 tracked-runtime unit/integration tests and the 8/8 simulator; hosted database checks were not rerun after the final offline UI/voice edits; external trace/Gemini evidence does not imply field accuracy; physical microphone recognition and audible playback require a consented device check. Final demo recording and applicant release sign-off are outstanding. See [submission checklist](SUBMISSION.md).

Future work is intentionally separate from the required assignment: real telephony, production identity/authorization, live operational scheduling, human-review queue delivery, durable audit reconciliation, deployment monitoring and broader load/language evaluations.


> **29 Dec release update:** [#1 / PR #10](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/pull/10) was merged after 17 failure/success regressions and actual localhost review passed. A failed/unconfirmed opt-out blocks contact pending staff review without claiming persistence; the pending hold is process-local, not a durable database write or restart guarantee. Fresh real database audit evidence remains open under [#4](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/issues/4).
