# Skill: privacy/redaction and safe human handoff

**Type:** Portable repository-local skill definition (markdown spec).
**Purpose:** Verify opt-out persistence and contact suppression, synthetic-only data, redaction of traces/logs, and human-handoff reasons.
**Applies to:** app/services/guardrails.py, db/mongo.py, .env.example, tests (privacy), LangSmith traces (planned).

## Input
- Guardrails + Mongo code, env config, trace artifacts (redacted), test results.

## Steps
1. Confirm opt-out: `customers.opt_out=true` + MongoDB `opt_outs` document; subsequent simulated contact suppressed (E08).
2. Confirm no real phone numbers, addresses, or customer data anywhere (synthetic-only; Paschim Bardhaman mock locations only).
3. Confirm `.env.example` contains variable names only, no real keys; no credentials or raw prompts in commits.
4. Confirm logs and LangSmith traces are redacted (no real phones/addresses).
5. Confirm every human-handoff decision stored in MongoDB `decisions` with a concise reason; reviewer accept/override recorded with reason.
6. Confirm demo evidence (queries, documents, trace links) contains no real PII.
7. Report: compliant / finding. Any PII leak is a blocking finding reported to Role G.

## Output
Privacy compliance note + handoff sample check.
