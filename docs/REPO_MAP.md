# Repository map | Shramii Voice AI Agent

**Status:** implemented prototype. This map describes the checked repository, not a proposed folder structure.

[README](../README.md) · [TRD](TRD.md) · [Design](DESIGN.md) · [Development phases](PHASES.md)

## Source code

```text
app/
├── agents/                 calling_agent, information_agent, scheduling_agent
├── api/                    main.py (FastAPI app), routes.py (adapters)
├── llm/                    adapter.py (optional Gemini structured extraction)
├── schemas/                requests, responses, extraction models
├── services/               booking, reschedule, retrieval, guardrails
├── ui/                     reviewer, simulator, verify_live, verify_gemini, evidence
│   └── static/             index.html, demo.css, demo.js, voice.js
├── workflow/               graph.py, state.py, routing.py
└── config.py               runtime modes and environment precedence

db/                         schema.sql, seed.py, postgres.py, mongo.py, isolated.py, provision.py
knowledge/                  faq.json, price_list.json
training/                   bilingual.jsonl (ten synthetic examples)
tests/                      unit/, integration/, concurrency/, browser/
docs/                       design, requirements, evidence, guide and delivery documents
```

## Interfaces to start with

| Need | Source / guide |
|---|---|
| Start FastAPI | [app/api/main.py](../app/api/main.py) · [installation](../README.md#installation) |
| Find reviewer routes | [app/ui/reviewer.py](../app/ui/reviewer.py) · [UI guide](UI_DEMO_GUIDE.md) |
| Inspect the state machine | [app/workflow/graph.py](../app/workflow/graph.py) · [state](../app/workflow/state.py) · [routing](../app/workflow/routing.py) |
| Inspect booking rules | [app/services/booking.py](../app/services/booking.py) · [PostgreSQL implementation](../db/postgres.py) |
| Locate retrieval/guardrails | [app/services/retrieval.py](../app/services/retrieval.py) · [guardrails](../app/services/guardrails.py) |
| Understand DB fixtures | [schema.sql](../db/schema.sql) · [seed.py](../db/seed.py) · [isolated verification](../db/isolated.py) |
| Review test evidence | [tests](../tests/) · [acceptance matrix](ACCEPTANCE_MATRIX.md) · [worklog](WORKLOG.md) |

## API overview

The actual FastAPI routes include `/call/record`, `/booking/claim`, `/booking/confirm`, `/booking/cancel`, `/booking/reschedule`, `/schedule/tomorrow`, `/opt-out` and `/health`. The HTML reviewer has separate mock-only `/demo` routes. Open `/docs` on the locally launched server for the actual OpenAPI schema. See the [TRD](TRD.md) for the exact interface contracts.

Configuration names live in [.env.example](../.env.example), and actual credentials remain outside version control. Work ownership and review rules are in [AGENTS.md](../AGENTS.md).
