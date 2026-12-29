# Integration design — one-page architecture

**Assignment scope:** Hindi/English simulated appliance repair appointments for synthetic customers in Durgapur, Asansol, Raniganj and Andal (Asia/Kolkata). Reviewer workflow is implemented locally; no-code and real telephony deployment are not included.

```mermaid
flowchart LR
    UI["Text / keypad<br/>local reviewer or CLI"] --> G["LangGraph<br/>typed state"]
    G --> C["Calling Agent"]
    G --> I["Information Agent"]
    C -->|"1 / 3"| I
    C -->|"2"| S["Scheduling Agent"]
    C -->|"invalid / no answer"| E["Record and end"]
    I -->|"validated intent"| S
    I -->|"FAQ / price"| R["Grounded retrieval<br/>JSON / pgvector"]
    I -->|"missing / unsafe"| H["Clarify or handoff"]
    I -->|"opt-out"| O["Suppress contact"]
    S -->|"mock"| V["In-memory scheduler"]
    S -->|"live transaction"| P[("PostgreSQL")]
    S -->|"failure"| H
    G -. "live evidence" .-> M[("MongoDB")]
    G -. "opt-in trace" .-> L["LangSmith"]
```

| Boundary | Implementation contract |
|---|---|
| Calling Agent | Key 1: confirm intent; 2: cancel; 3: reschedule. Invalid or unanswered calls terminate without booking mutation. Persisted opt-out suppresses later simulated outbound contact. |
| Information Agent | Hindi/English extraction yields validated appliance issue, landmark, preferred time and language. Optional Gemini is separated from deterministic scheduling. FAQ/price responses require evidence; missing or unsafe information triggers clarification or handoff. |
| Scheduling Agent | PostgreSQL enforces the unique active technician/timestamp. Rescheduling secures the target and closes the original visit in one transaction; failed target claim preserves the original. Eligible waitlist refill can accompany a successful cancellation or reschedule. A request ledger preserves original results across retries. |
| Audit / review | MongoDB associates transcripts, validated extractions when present, and decisions by session ID. LangSmith tracing is explicitly enabled with inputs/outputs hidden. The mock reviewer uses its own in-memory scheduler and synthetic fixtures; it does not call Gemini. |

## No-code integration contract (proposed, not deployed)

1. Receive a simulated text/keypad turn, retain its session ID, and display the returned decision, reason and evidence IDs. An optional browser microphone yields editable text only; no audio is stored by Shramii.
2. Route a handoff to the human coordinator, who can inspect MongoDB `decisions` filtered by `handoff: true`.
3. Read the current schedule with `GET /schedule/tomorrow`; invoke the booking API only for an explicit scheduling action carrying an operation-specific stable idempotency key. Never write booking state directly from a no-code flow or model.
4. Keep booking authority in PostgreSQL and review/audit evidence in MongoDB. Use synthetic data only; production identity/authentication, privacy and external calling would need separate engineering and consent.

**Build and evidence:** [Architecture](DESIGN.md) · [Acceptance matrix](ACCEPTANCE_MATRIX.md) · [Test evidence](WORKLOG.md) · [Demonstration queries](DEMO_SCRIPT.md).


> **29 Dec release update:** [#1 / PR #10](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/pull/10) was merged after 17 failure/success regressions and actual localhost review passed. A failed/unconfirmed opt-out blocks contact pending staff review without claiming persistence; the pending hold is process-local, not a durable database write or restart guarantee. Fresh real database audit evidence remains open under [#4](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/issues/4).
