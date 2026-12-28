# docs/DESIGN.md — Architecture and design

**Status:** Planned. Not implemented.
**Owner:** Role A — Architecture / project lead.
**Cross-links:** docs/TRD.md, docs/PHASES.md, docs/GUARDRAILS.md, docs/DECISIONS.md.

## 1. Architecture (planned)

Three LangGraph nodes wired by a state graph; PostgreSQL as booking truth; MongoDB for transcripts/decisions; pgvector for FAQ/price retrieval; FastAPI as a thin text-simulation API; LangSmith for traces.

```
+------------------+      +------------------+      +----------------------+
|   Customer       |      |  Calling Agent   |      | Information Agent    |
| (text sim, hi/en)|────►|  DTMF 1/2/3      |─────►|  structured JSON     |
+------------------+      +------------------+      +----------------------+
                                                 │
                                                 ▼
                                      +------------------+
                                      | Decision/Sched.  |
                                      | Agent            |
                                      +------------------+
                                                 │
         +-------------------+                   │
         |                   ▼                   │
   +-----------+      +-------------+      +----------+
   | PostgreSQL|      |   MongoDB   |      | LangSmith|
   | (booking  |      | (transcript,|      | traces   |
   |  truth)   |      |  decisions) |      +----------+
   +-----------+      +-------------+
         ▲
   pgvector RAG (FAQ + price list)
```

## 2. Mermaid diagrams

### Sequence: routine confirmation call

```mermaid
sequenceDiagram
    participant C as Customer (text sim)
    participant CA as Calling Agent
    participant IA as Information Agent
    participant SA as Scheduling Agent
    participant PG as PostgreSQL
    participant MG as MongoDB
    participant LS as LangSmith
    C->>CA: "Press 1 to confirm, 2 to cancel, 3 to reschedule"
    CA->>CA: record DTMF=1 → outcome=confirmed
    CA->>PG: UPDATE visit status → confirmed (transaction, idempotency key)
    PG-->>CA: success
    CA->>LS: trace event (call answered)
    CA->>MG: transcript + call response document
    CA-->>C: Confirmation saved
```

### RAG abstention + human handoff (burning smell)

```mermaid
sequenceDiagram
    participant C as Customer
    participant IA as Information Agent
    participant RAG as pgvector FAQ/price
    participant SA as Scheduling Agent
    participant MG as MongoDB
    participant H as Human reviewer
    C->>IA: "My heater smells like it's burning"
    IA->>RAG: search FAQ
    RAG-->>IA: no exact evidence / safety topic
    IA->>IA: abstain; no repair advice
    IA->>SA: urgent handoff request
    SA->>MG: decision document, handoff=true, reason="burning smell — safety escalation"
    SA->>H: alert for review
    SA-->>C: safety guidance + escalation message
```

### State machine: booking lifecycle

```mermaid
stateDiagram-v2
    [*] --> Available
    Available --> Held : optional bounded hold (injectable clock TTL)
    Held --> Confirmed : confirm before expiry
    Held --> Available : hold expires (DB time)
    Confirmed --> Cancelled : customer / technician cancel
    Cancelled --> Available : slot released, waitlist promoted
    Available --> [*] : completed
    Confirmed --> HumanReview : urgent / ambiguous
```

## 3. Database ER model (textual, PostgreSQL)

```
locations 1──N technicians
skills     N──M technicians (via technician_skills)
technicians 1──N visits
customers  1──N visits
customers  1──N waitlist
visits     1──N call_responses
visits     1──N schedules (one row per technician/day)
faqs       1 (pgvector retrieval)
price_list 1 (read-only reference)
```

## 4. Agent routing (LangGraph)

- Entry: `calling_agent` → records DTMF outcome.
- Branch on outcome: confirmed → `information_agent` (if follow-up needed) → `scheduling_agent`; cancelled → waitlist evaluation in same transaction; reschedule → `information_agent` for new preferred time → `scheduling_agent`; invalid / no_answer → persist outcome, terminate without booking mutation.
- `scheduling_agent` → double-booking check → eligible waitlist ranking → decision + reason → either confirm or `interrupt` for human review.
- Human review branch persists to MongoDB `decisions` and waits for coordinator action.

## 5. Tradeoff analysis

| Choice | Reason accepted | Alternative rejected |
|---|---|---|
| PostgreSQL + pgvector for RAG | One DB to operate locally; ACID for booking; no separate vector store | Elasticsearch (explicitly out of scope; ops cost) |
| MongoDB for transcripts/decisions | Unstructured LLM output fits documents | Separate SQL tables (over-normalized for transcripts) |
| Three LangGraph nodes | Matches assignment exactly; easy to explain in 20-min review | Micro-agent per intent (too many moving parts) |
| Deterministic scheduler + typed extraction | Scoring weight on logic/testing 30; interview-explainable | Pure LLM scheduling (unverifiable, untrusted) |
| Optional bounded hold | Assignment constraint allows it; adds realism | Redis as booking authority (forbidden: Redis cannot authorize) |
| Text simulation | Sufficient per AUTH 7; no real telephony | Browser speech (Phase 7 only) |

## 6. Failure states

| State | Trigger | Recovery |
|---|---|---|
| Double-booking attempt | two concurrent requests, same tech/time | one wins; loser gets slot-unavailable + eligible alternative |
| Stale hold | hold TTL expired by DB time | auto-release to available; reject stale confirmation |
| LLM output invalid | Pydantic validation fails | abstain or human handoff; no DB mutation |
| RAG no-hit | no FAQ evidence above threshold | abstain; explicit inability to answer |
| Opt-out customer | E08 | all subsequent simulated contact suppressed |
| LangSmith gap | tracing unavailable | run locally; record gap in WORKLOG; never mock a trace |
