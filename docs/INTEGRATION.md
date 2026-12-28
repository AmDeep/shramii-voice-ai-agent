# Shramii integration design

**Scope** · Text-simulated Hindi and English repair appointments for synthetic customers in Durgapur, Asansol, Raniganj and Andal. All scheduling uses Asia/Kolkata.

```mermaid
flowchart LR
    UI[Text simulator or local FastAPI] --> G[LangGraph state]
    G --> C[Calling Agent]
    C -->|confirm or reschedule| I[Information Agent]
    C -->|cancel| S[Scheduling Agent]
    C -->|invalid or no answer| X[Record outcome and end]
    I -->|validated fields| S
    I -->|FAQ or price question| R[pgvector bilingual evidence]
    I -->|urgent or ambiguous| H[Human review]
    S <-->|transaction| P[(PostgreSQL)]
    S -->|cannot book| H
    G --> M[(MongoDB transcripts, extractions and decisions)]
    G -.-> L[LangSmith redacted traces]
```

| Boundary | Contract and rationale |
|---|---|
| Calling Agent | Key 1 confirms intent, 2 requests cancellation, and 3 requests rescheduling. Invalid or unanswered calls end without a booking mutation. A persisted opt-out suppresses later outbound simulation. |
| Information Agent | Hindi and English input yields a validated appliance problem, landmark, preferred time and language. Gemini is opt-in. Safety or ambiguity can route the turn to a coordinator. FAQ and price answers require evidence IDs. |
| Scheduling Agent | PostgreSQL owns booking state and the unique active-slot constraint. A reschedule secures the target and closes the original visit in one transaction. Cancellation or rescheduling can refill the vacated slot in that transaction. A request ledger preserves the original result for safe retries. |
| Audit and review | MongoDB links a transcript, any validated extraction and a decision by session ID. LangSmith can capture a separately enabled trace with inputs and outputs hidden. |

## No-code handoff

A future no-code workflow can receive the simulated turn, keep its session ID, and display the returned handoff reason to a coordinator. The coordinator queue reads MongoDB decisions filtered on `handoff: true`. Read the current schedule through `GET /schedule/tomorrow`. Use the booking API for explicit scheduling actions and pass a stable idempotency key for the intended action. The no-code workflow can route responses and display evidence IDs. Booking authority stays in PostgreSQL. This interface design was prepared for the assignment and was not deployed.
