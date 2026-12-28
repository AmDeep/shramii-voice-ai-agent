# docs/REPO_MAP.md — Intended file tree and interfaces

**Status:** Intended tree (Phase Zero). Files marked "planned" do not exist yet; no empty stubs are created.
**Owner:** Role A — Architecture / project lead.
**Cross-links:** docs/TRD.md, docs/PHASES.md, docs/ACCEPTANCE_MATRIX.md.

## Intended tree

```
shramii-assignment/                 (repo root — documentation phase)
├── README.md
├── AGENTS.md
├── .env.example                    (names only, no real keys)
├── .gitignore
├── requirements.txt                (planned, Phase 1 — pinned versions)
├── app/
│   ├── __init__.py
│   ├── agents/
│   │   ├── calling_agent.py        (planned: Phase 2 — Role C)
│   │   ├── information_agent.py    (planned: Phase 2 — Role C)
│   │   └── scheduling_agent.py     (planned: Phase 2 — Role C)
│   ├── workflow/
│   │   ├── state.py                (planned: Phase 1 — Role A — GraphState TypedDict)
│   │   ├── graph.py                (planned: Phase 2 — Role C — LangGraph builder)
│   │   └── routing.py              (planned: Phase 2 — Role C — conditional edges)
│   ├── services/
│   │   ├── booking.py              (planned: Phase 4 — Role B — transactions)
│   │   ├── waitlist.py             (planned: Phase 4 — Role B — eligibility/ranking)
│   │   ├── retrieval.py            (planned: Phase 3 — Role D — pgvector RAG)
│   │   └── guardrails.py           (planned: Phase 3 — Role D — safety/abstention)
│   ├── db/
│   │   ├── postgres.py             (planned: Phase 4 — Role B — SQL client)
│   │   ├── mongo.py                (planned: Phase 3/4 — Role B/D — Mongo client)
│   │   ├── schema.sql              (planned: Phase 1 — Role B — DDL + indexes)
│   │   └── seed.py                 (planned: Phase 1 — Role B — synthetic fixtures)
│   ├── schemas/
│   │   ├── requests.py             (planned: Phase 2 — Role C)
│   │   ├── responses.py            (planned: Phase 2 — Role C)
│   │   └── extraction.py           (planned: Phase 2 — Role C/D — Pydantic extraction)
│   ├── api/
│   │   ├── routes.py               (planned: Phase 4 — Role C — FastAPI routes)
│   │   └── main.py                 (planned: Phase 4 — Role C — app + health)
│   └── ui/                         (planned later: text simulator; speech Phase 7 only)
├── knowledge/
│   ├── faq.json                    (planned: Phase 1 — synthetic FAQ, Role D)
│   └── price_list.json             (planned: Phase 1 — price bands only, Role D)
├── training/
│   └── bilingual.jsonl             (planned: Phase 1 — 10 examples, Role F)
├── tests/
│   ├── unit/
│   │   ├── test_scheduler.py       (planned: Phase 1 — Role E)
│   │   ├── test_fixtures.py        (planned: Phase 1 — Role E)
│   │   ├── test_hold_expiry.py     (planned: Phase 4 — Role E — extra X2)
│   │   ├── test_waitlist.py        (planned: Phase 4 — Role E — extra X4)
│   │   └── test_retrieval.py       (planned: Phase 3 — Role E — extra X6)
│   ├── integration/
│   │   └── test_e01_to_e08.py      (planned: Phase 4 — Role E)
│   ├── concurrency/
│   │   └── test_double_booking.py  (planned: Phase 4 — Role E — extra X1)
│   └── evals/
│       └── trace_plan.py           (planned: Phase 5 — Role E)
├── docs/
│   ├── PRD.md | TRD.md | DESIGN.md | PHASES.md
│   ├── ACCEPTANCE_MATRIX.md | EVALS.md | GUARDRAILS.md
│   ├── INTEGRATION.md | DEMO_SCRIPT.md | DECISIONS.md
│   ├── WORKLOG.md | REPO_MAP.md | HOOK_STRATEGY.md | GO_NO_GO.md
│   └── diagram.mmd                 (planned: workflow diagram, Role F)
├── .agents/
│   └── roles/
│       ├── role_architect.md       (Role A)
│       ├── role_database_engineer.md (Role B)
│       ├── role_workflow_engineer.md (Role C)
│       ├── role_retrieval_engineer.md (Role D)
│       ├── role_qa_engineer.md     (Role E)
│       ├── role_demo_engineer.md   (Role F)
│       └── role_reviewer.md        (Role G)
├── .skills/
│   ├── requirements_to_test.md
│   ├── langgraph_state_route.md
│   ├── postgres_scheduling.md
│   ├── grounded_rag.md
│   ├── privacy_handoff.md
│   └── regression_documentation.md
└── demo_video.*                    (planned: Phase 6, local file only, not published)
```

## Interface contracts (planned, not implemented)

- `GraphState` (TypedDict): session_id, channel, turn, customer_id, visit_id, appliance_problem, address_landmark, preferred_time, lang, extracted, call_response, decision, handoff, handoff_reason, opt_out, evidence_ids, abstained, error.
- `Extraction` (Pydantic): appliance_problem: str; address_landmark: str; preferred_time: datetime (Asia/Kolkata); lang: Literal["hi","en","mixed"].
- `CallResponse.outcome`: Literal["confirmed","cancelled","reschedule","invalid","no_answer"].
- `Decision`: technician_id, slot, reason: str, handoff: bool, handoff_reason: Optional[str].
- `POST /simulate/call`, `POST /information/extract`, `POST /schedule/decide`, `GET /schedule/tomorrow`, `POST /opt-out`, `GET /health`.

## Configuration (not duplicated)

Environment variables only in `.env.example`; no configuration duplicated across docs and code.
