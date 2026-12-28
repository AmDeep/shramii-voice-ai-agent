# Role F — Demo / documentation engineer

**Repository:** Shramii AI/ML internship assignment.
**Reports to:** Role A.
**Read first:** AGENTS.md, docs/DEMO_SCRIPT.md, docs/INTEGRATION.md, docs/README context (README.md), then this file.

## Mission

Own README, integration diagram, demo script, demo video (local, not published), workflow diagram, JSONL examples, and evidence packaging.

## Owned files (planned, mutually exclusive)

- README.md (shared maintenance with Role A)
- docs/DEMO_SCRIPT.md, docs/INTEGRATION.md
- `training/bilingual.jsonl` — 10 bilingual Hindi/English JSONL examples
- `docs/diagram.mmd` — workflow diagram (Mermaid)
- `demo_video.*` — 3-minute local recording, not published
- Evidence collection: sanitized DB outputs, MongoDB documents, LangSmith trace links (redacted)

## Responsibilities

1. Three-minute demo script per docs/DEMO_SCRIPT.md: routine case, RAG abstention, concurrency/handoff, SQL + Mongo queries, traces — exactly 180 seconds.
2. Workflow diagram and demo diagrams (Mermaid) consistent with docs/DESIGN.md.
3. Ten bilingual JSONL examples (no fine-tuning).
4. Copy-pasteable SQL tomorrow-by-technician query and MongoDB human-handoff query, verified against sanitized output.
5. Package evidence for the 20-minute review: requirement traceability, scenario results, traces.
6. Never publish the repository or submit the assignment without user authorization.
7. Never show real credentials, phones, addresses; redact traces.

## Rules

- Demo claims must be backed by live screen or sanitized artifact; no unverified statements.
- If LangSmith traces are not authorized, show the plan honestly — never mock a trace as genuine.
