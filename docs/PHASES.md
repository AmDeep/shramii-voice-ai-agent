# Implementation roadmap & verification checkpoints

> **Current snapshot** · Core workflow implemented and verified on synthetic data. Local reviewer demo: GO. Final applicant submission: remaining checklist gates must be closed; see [submission checklist](SUBMISSION.md).

[Architecture](DESIGN.md) · [Product requirements](PRD.md) · [Technical requirements](TRD.md) · [Acceptance matrix](ACCEPTANCE_MATRIX.md) · [Worklog](WORKLOG.md)

This plan was originally opened at Phase Zero and has evolved into an implementation and evidence tracker. The statuses below describe the latest recorded checkpoints, not promises that every path has been retested against current head. The assignment deadline is 29 December 2026 at approximately 18:03 IST.

## 1. Dependency-aware delivery map

```mermaid
flowchart LR
    P0["0 · Specify"]
    P1["1 · Fixtures and scheduler"]
    P2["2 · Agent workflow"]
    P3["3 · Retrieval and safety"]
    P4["4 · DB integration"]
    P5["5 · Evidence and evals"]
    P6["6 · Reviewer handoff"]
    P7["7 · Optional browser voice"]
    P0 --> P1 --> P2 --> P3 --> P4 --> P5 --> P6
    P6 --> P7
    classDef complete fill:#dff4e8,stroke:#26814b,color:#17412a
    classDef partial fill:#fff1da,stroke:#b67a13,color:#624307
    class P0,P1,P2,P3,P4,P5 complete
    class P6,P7 partial
```

Green denotes recorded implementation/verification; amber denotes remaining submission or optional device checks. Final release readiness is not implied by phase color.

| Phase | Status | Outcome / exit evidence |
|---|---|---|
| 0 — Documentation and agent roles | Completed | Requirements, agent ownership, guardrails, evidence standards and Phase Zero checkpoint |
| 1 — Foundation and synthetic data | Completed | Schema, fixtures, deterministic scheduling and unit tests |
| 2 — Graph and bilingual extraction | Implemented / verified | Three principal agent nodes, typed state, conditional edges, mock simulator |
| 3 — Retrieval and safe outcomes | Implemented / verified | FAQ/price grounding, abstention, urgent handoff, opt-out; E01–E08 |
| 4 — Database integration | Verified at hosted checkpoint | Disposable Neon schemas, Atlas evidence, atomic booking/rescheduling, ledger replay and concurrency |
| 5 — Evaluation and external evidence | Core evidence verified | Recorded database checks, real redacted traces, live synthetic bilingual Gemini verifier; final sign-off remains |
| 6 — Reviewer and submission | Demo GO; submission gate open | Reproducible local browser UI, scenario checks, guide, documentation, trace links; record final video and verify access |
| 7 — Optional voice | Implemented / partially verified | Simulated recognition and fallback, explicit send; no physical mic/playback verification or real calling |

## 2. Phase outputs and ownership

| Phase | Primary implementation / deliverables | Verification |
|---|---|---|
| 0 | [AGENTS](../AGENTS.md), [PRD](PRD.md), [TRD](TRD.md), [guardrails](GUARDRAILS.md), [decisions](DECISIONS.md) | Documentation review; old GO/NO-GO is a historical checkpoint, not current readiness |
| 1 | [SQL schema](../db/schema.sql), [seed](../db/seed.py), [scheduler](../app/services/booking.py), [bilingual examples](../training/bilingual.jsonl) | Fixture counts, reproducibility, deterministic scheduler tests |
| 2 | [Agents](../app/agents/), [graph](../app/workflow/graph.py), [state](../app/workflow/state.py), [extraction](../app/schemas/extraction.py) | Confirm/cancel/reschedule/invalid/no-answer, correction, language and ambiguity handling |
| 3 | [Retrieval](../app/services/retrieval.py), [guardrails](../app/services/guardrails.py), [MongoDB](../db/mongo.py) | Evidence-matched prices/FAQs, handoff and abstention; opt-out suppression |
| 4 | [PostgreSQL adapter](../db/postgres.py), [API](../app/api/main.py), [concurrency tests](../tests/concurrency/) | One active competing booking, safe retries, rollback, expiry, ownership and atomic waitlist refill |
| 5 | [Simulator](../app/ui/simulator.py), [live verifier](../app/ui/verify_live.py), [Gemini verifier](../app/ui/verify_gemini.py), [integration tests](../tests/integration/) | E01–E08, actual test logs, DB evidence, two traces, two bilingual live extraction results |
| 6 | [Reviewer adapter](../app/ui/reviewer.py), [browser tests](../tests/browser/reviewer.mjs), [UI guide](UI_DEMO_GUIDE.md), [demo script](DEMO_SCRIPT.md), [one-page design](INTEGRATION.md) | Browser interactions at desktop/mobile sizes; explicit mock mode; no hidden model requests |
| 7 | [Optional voice client](../app/ui/static/voice.js), reviewer input validation | Edited transcript, explicit send, denied/unsupported recognition fallback; simulated speech and test coverage |

### Key development decisions

- Keep booking rules and writes deterministic, independent of provider availability.
- Implement synthetic customer ownership and request identity checks within scheduler/repository logic; no production authentication claim.
- Preserve relative-time reference, explicit hold identity, and original booking when a reschedule fails.
- Use pgvector over deterministic term embeddings with explicit lexical evidence checks; no generated prices.
- Keep mock UI/simulator usable offline; live Gemini, database and tracing checks have their own gates.
- Avoid expanding scope into telephony, payments or a separate search/database cluster for the assignment.

## 3. Recorded verification milestones

| Checkpoint | Recorded outcome | Boundary |
|---|---|---|
| Offline reviewer and optional voice (historical) | 142 passed; 10 hosted PostgreSQL tests skipped | 28 Dec checkpoint using explicit mock mode |
| Final 29 Dec integration | 276 passed locally and hosted, 8/8 simulator | Calendar browser regression, booking validation, schedule and opt-out scope; real DB not rerun |
| Mandatory scenario simulator | E01–E08 passed | No real customer messages or model calls |
| Browser reviewer | Desktop/mobile interaction and native permission-denial fallback passed; simulated speech events covered | Physical microphone recognition and audible playback not verified |
| Hosted PostgreSQL / concurrency | 11 passed at prior hosted checkpoint | Dedicated disposable schemas; not rerun after final offline UI/voice changes |
| Live graph/database | Booking, handoffs, DTMF 3 replay, opt-out, pgvector evidence and Atlas reads verified | Synthetic data; separate from browser UI |
| Bilingual Gemini | 2 qualifying final synthetic extractions matched expected fields within bounded lexical equivalence | Prior Free Tier verified; no live inference in reviewer |
| LangSmith | Successful booking and urgent handoff trace roots plus 17 redacted spans read back; public reviewer links checked while signed out | Existing recorded trees; no new trace emitted for UI |
| Dependencies | Fresh isolated Windows pinned install and `pip check` pass on 29 December; 141 tracked-runtime tests and 8/8 simulator pass | Historical inherited conflicts documented; no production deployment claimed |

Refer to the dated [worklog](WORKLOG.md) for exact commands/results and the [acceptance matrix](ACCEPTANCE_MATRIX.md) for R/E requirement mapping.

## 4. Final submission checklist

1. Reproduce the local demo using the [quickstart](../README.md) and [UI guide](UI_DEMO_GUIDE.md).
2. Record the three-minute walkthrough using the [demo script](DEMO_SCRIPT.md). Confirm the final video link plays in a signed-out session and exposes no credentials or private data.
3. Verify the reviewer can access the repository, one-page design, required source/data files, and the existing two reviewer trace links. Keep unpublished/unverified demo links as placeholders until checked.
4. Document the successful isolated setup distinctly from historical inherited conflicts and disclose remaining physical speech limitations.
5. Complete independent/applicant review, then send the final employer reply according to the [submission checklist](SUBMISSION.md).

New features, performance tuning, production hosting, no-code deployment, and external telephony are **not** required to close the submission and should not delay mandatory evidence or the recording.


> **29 Dec release update:** [#1 / PR #10](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/pull/10) was merged after 17 failure/success regressions and actual localhost review passed. A failed/unconfirmed opt-out blocks contact pending staff review without claiming persistence; the pending hold is process-local, not a durable database write or restart guarantee. Fresh real database audit evidence remains open under [#4](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/issues/4).
