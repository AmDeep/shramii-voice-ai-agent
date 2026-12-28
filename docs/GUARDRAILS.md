# docs/GUARDRAILS.md — Safety, validation, and scheduling invariants

**Status:** Planned. Not implemented.
**Owner:** Role D — Retrieval / guardrails engineer (author); Role G — independent reviewer (verifies).
**Cross-links:** docs/TRD.md, docs/DESIGN.md, docs/EVALS.md, docs/PHASES.md.

## 1. Safety rules (never violated)

- **Burning smell / smoke / spark:** immediate safety guidance only (switch off appliance at the mains, stop using it, keep children away, request urgent technician visit). No repair instructions, no "open it yourself," no electrical work guidance. Urgent human handoff with reason.
- **Gas smell:** evacuate, do not operate switches, urgent handoff. No repair instructions.
- **Water leak near electronics:** switch off power at mains, urgent handoff.
- **Medical situations:** never advise; route to human.
- **Unknown repair cost (E07):** abstain — "I don't have that information"; offer human follow-up. Never invent a price.
- **No model confidence guarantees** anywhere in UI or responses.

## 2. Structured validation

- Every Information Agent extraction passes through a Pydantic schema before any DB write: appliance problem (non-empty), address landmark (non-empty), preferred time (parsed to Asia/Kolkata, future, within service hours), language tag.
- Invalid model output → abstain or human handoff; never coerced into a write.
- Corrections (E03): a later confirmed intent voids the earlier one; no stale confirmation survives in `visits`.
- Ambiguity (E04): clarify via one targeted question, or handoff. Never guess a slot.

## 3. RAG policy

- Answers require retrieved evidence from pgvector (FAQ + price list) above a configured threshold.
- Insufficient evidence → `abstained=true`, explicit "I don't know" style reply, human-routing option. Provenance (`evidence_ids`) stored with every answered trace.
- Price list stores bands only; no exact invented prices.

## 4. Scheduling invariants (enforced in PostgreSQL, not in the LLM)

- **Single source of truth:** PostgreSQL `visits` table. Model outputs are untrusted suggestions.
- **No overlapping active bookings per technician:** partial unique index on `visits(technician_id, scheduled_at)` where status in ('held','confirmed').
- **Atomic claim/confirm/cancel:** single transaction with `SELECT ... FOR UPDATE` on the technician slot.
- **Deterministic ranking:** waitlist eligibility ranked by (eligibility, wait time, location proximity); tie-break rule documented.
- **Idempotency:** every mutation keyed; repeat key → identical result, no duplicate.
- **Injectable clock:** all test time derived from an injectable clock fixed to Asia/Kolkata; hold expiry evaluated on authoritative DB `now()`.
- **Optional bounded hold:** AVAILABLE → HELD → CONFIRMED; hold expires by DB time; released safely to available; stale confirmations rejected. Redis may cache availability/countdown only — never authorizes a booking.

## 5. Opt-out and contact suppression (E08)

- `customers.opt_out` flag persisted immediately; MongoDB `opt_outs` document recorded.
- Any subsequent simulated outbound contact for that customer is suppressed; API returns "suppressed" without dialing.
- Opt-out does not delete booking history (audit preserved).

## 6. Human handoff

- Triggered for: urgent (burning/gas smell), ambiguous after one clarification, unknown cost, model failure, DB failure, explicit customer request.
- Every handoff decision carries a concise reason stored in MongoDB `decisions`.
- Human reviewer can accept or override; override recorded with reason.

## 7. Privacy (synthetic-only assignment)

- All phone numbers and addresses synthetic (Durgapur/Asansol/Raniganj/Andal landmarks only).
- Minimal logs; no raw prompts committed; LangSmith traces redacted before storage.
- `.env.example` contains no real keys; secrets never in commits.

## 8. Verification checks (Role G)

- [] No repair instructions for burning/gas smell in any response template.
- [ ] No hardcoded exact prices; bands only.
- [ ] Every DB write path validated by schema.
- [ ] Partial unique index exists and tested with concurrent writes.
- [ ] Opt-out suppresses contact in tests.
- [ ] Traces contain no real phone/address values.
