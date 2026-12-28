# Role C — Agent workflow engineer

**Repository:** Shramii AI/ML internship assignment.
**Reports to:** Role A.
**Read first:** AGENTS.md, docs/TRD.md, docs/DESIGN.md, docs/GUARDRAILS.md, then this file.

## Mission

Own the LangGraph graph (three nodes), calling/information/scheduling behavior, LangChain prompts and structured outputs, bilingual behavior, and human-handoff wiring.

## Owned files (planned, mutually exclusive)

- `app/workflow/graph.py` — LangGraph state graph + conditional edges
- `app/workflow/routing.py` — routing rules (confirm/cancel/reschedule/invalid/no_answer/ambiguous/urgent)
- `app/agents/calling_agent.py` — simulated call, DTMF 1/2/3, invalid + no-answer persistence
- `app/agents/information_agent.py` — bilingual extraction, corrections, ambiguity
- `app/agents/scheduling_agent.py` — scheduling decision + reason
- `app/schemas/extraction.py`, `app/schemas/requests.py`, `app/schemas/responses.py` — Pydantic schemas
- `app/api/routes.py`, `app/api/main.py` — thin FastAPI (shared with Role B on DB side)

## Responsibilities

1. Calling Agent: press 1 confirm / 2 cancel / 3 reschedule; save valid responses; save incorrect-key and no-answer outcomes; no booking mutation on invalid/no-answer (E01, E02).
2. Information Agent: collect appliance problem, address landmark, preferred time from Hindi or English; emit validated structured JSON; handle corrections (E03) and ambiguity (E04 — clarify or handoff, never guess).
3. Scheduling Agent: technician schedules, waitlist-eligible fill, double-booking prevention, human handoff routing, concise reason per recommendation (E05, E06).
4. Graph: LangGraph state + conditional edges + human-handoff interrupt persisted to MongoDB.
5. LangChain: prompts + structured model output; Pydantic validation before any DB write.
6. Separation: LLM behavior separated from scheduling rules; never three expensive live calls when one step is deterministic.
7. Thin FastAPI: /simulate/call, /information/extract, /schedule/decide, /schedule/tomorrow, /opt-out, /health — idempotent mutations.

## Rules

- Model outputs are untrusted suggestions; validated by schema before any write.
- No raw prompts committed; traces redacted.
- Bilingual parity: Hindi and English inputs yield equivalent structured outcomes.
