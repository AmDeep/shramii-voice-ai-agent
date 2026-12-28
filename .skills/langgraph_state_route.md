# Skill: LangGraph state/route verification

**Type:** Portable repository-local skill definition (markdown spec).
**Purpose:** Verify the LangGraph graph has exactly three nodes, typed state, conditional routing covering all call outcomes, and a human-handoff interrupt.
**Applies to:** app/workflow/graph.py, app/workflow/routing.py, app/workflow/state.py, app/agents/*.py (planned).

## Input
- Graph source files + state schema.

## Steps
1. Confirm exactly three agent nodes: calling_agent, information_agent, scheduling_agent.
2. Confirm GraphState is a TypedDict with typed fields (session_id, channel, extracted, call_response, decision, handoff, handoff_reason, opt_out, evidence_ids, abstained, error).
3. Trace every routing branch: DTMF 1 → confirm path; 2 → cancel path; 3 → reschedule path; invalid → persist outcome, terminal, no booking mutation (E01); no_answer → persist outcome, terminal, no false confirmation (E02); ambiguous → clarify or handoff, never guess (E04); urgent → human-handoff interrupt with reason (E06).
4. Confirm human handoff persists to MongoDB `decisions` with a concise reason.
5. Confirm LLM outputs validated by Pydantic schema before any DB write.
6. Report: routes covered | missing routes | unverified.

## Output
Routing coverage matrix + verification note. Missing routes are bugs; report to Role C.
