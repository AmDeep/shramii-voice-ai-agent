# data/ — Synthetic dataset layout (Phase 4B)

This repository keeps its synthetic dataset under the physical paths below
(`knowledge/`, `training/`, `db/seed.py`, `tests/`). The logical `data/`
layout from the assignment maps one-to-one to those paths: nothing is
duplicated — each logical location has a single physical source of truth.

## data/knowledge → knowledge/

- `knowledge/faq.json` — synthetic FAQ entries, each with an explicit `id`
  (faq-1 … faq-7) and `evidence_url` provenance. Covers services, booking,
  burning-smell safety, cancel/reschedule, opt-out, service hours, escalation.
- `knowledge/price_list.json` — synthetic price bands (demo-labeled, not fixed
  quotes), ids price-1 … price-3, currency INR, valid_from 2026-12-01.

## data/extraction_examples → training/bilingual.jsonl

- 10 bilingual JSONL examples (5 English, 5 Hindi), ids ex-1 … ex-10.
- Each example carries `input` plus an `extraction` object matching
  `app/schemas/extraction.py` (Extraction: appliance_problem, address_landmark,
  preferred_time, lang). Validated by `tests/unit/test_fixtures.py`
  (`test_bilingual_examples_match_extraction_schema`).
- Human-labelled expected JSON; not generated from the model being evaluated.

## data/seed → db/seed.py

- `build_fixture_records()`: 4 locations (Paschim Bardhaman: Durgapur,
  Asansol, Raniganj, Andal), 3 technicians, 3 skills, 10 booked visits for
  tomorrow (Asia/Kolkata), 4 waitlist customers (3 eligible, 1 ineligible).
- Idempotent and deterministic: calling it twice yields identical data.
- Verified by `tests/unit/test_fixtures.py` (counts, idempotency, tomorrow
  scheduling, waitlist mix).

## data/evals → tests/

- `tests/integration/test_e01_to_e08.py` — mandatory scenarios E01–E08
  (invalid key, no answer, correction, ambiguous time, double booking, burning
  smell, unknown cost, opt-out) run through the LangGraph graph in mock mode.
- `tests/unit/test_scheduler.py`, `tests/unit/test_scheduling_agent.py` —
  deterministic scheduler unit tests (claim/confirm/cancel, idempotency,
  double-booking prevention, waitlist ranking).
- `tests/concurrency/test_postgres_concurrency.py` — concurrency (exactly one
  winner), idempotent retry, hold expiry by DB time, waitlist promotion,
  ownership validation. Runs against live PostgreSQL when DATABASE_URL is set;
  skips gracefully otherwise.

## Rules

- Synthetic data only: no real names, phone numbers, or addresses. Paschim
  Bardhaman mock locations only; Asia/Kolkata everywhere.
- No real telephony, payments, or non-consenting calls; text simulation suffices.
- No invented pricing: price bands only, never exact invented prices.
- No model confidence guarantees; no medical/repair safety instructions beyond
  burning/gas smell → safety guidance + human escalation.
- No fine-tuning; extraction examples are fixed, human-labelled fixtures.
