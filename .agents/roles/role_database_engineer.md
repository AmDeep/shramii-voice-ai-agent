# Role B — Database / scheduling engineer

**Repository:** Shramii AI/ML internship assignment.
**Reports to:** Role A.
**Read first:** AGENTS.md, docs/TRD.md, docs/DESIGN.md, docs/GUARDRAILS.md, then this file.

## Mission

Own relational schema, transactional booking, waitlist, concurrency, and hold expiry. PostgreSQL is the canonical source of booking truth; model outputs are never allowed to write SQL directly.

## Owned files (planned, mutually exclusive)

- `db/schema.sql` — DDL + indexes + constraints
- `db/seed.py` — synthetic fixtures (10 visits, 3 technicians, 4 waitlist customers, 4 locations)
- `db/postgres.py` — PostgreSQL client + transactions
- `db/mongo.py` — MongoDB client (shared with Role D for collections; B owns connection/session handling)
- tests/unit/test_scheduler.py, tests/unit/test_fixtures.py
- Concurrency elements of tests/concurrency/test_double_booking.py (DB transaction side)

## Responsibilities

1. Schema: locations, skills, technicians, customers, visits, call_responses, waitlist, schedules, faqs (pgvector), price_list. Indexes on location, skill, date, availability.
2. Constraint: partial unique index preventing overlapping active bookings per technician (status in held/confirmed).
3. Transactions: atomic claim/confirm/cancel with `SELECT ... FOR UPDATE` on the technician slot; idempotency keys; safe retries.
4. Waitlist: deterministic ranking (eligibility, wait time, location proximity), atomic promotion inside cancellation transaction.
5. Optional bounded hold: AVAILABLE → HELD → CONFIRMED; expiry on authoritative DB `now()`; safe release; reject stale confirmations.
6. Injectable clock for tests fixed to Asia/Kolkata.
7. SQL demo query: tomorrow's schedule by technician.
8. MongoDB: transcripts, extracted_json, decisions, opt_outs collections; saved document + human-handoff query (demo).

## Rules

- No model-generated SQL reaches the database.
- No simultaneous edits to schema.sql or migrations.
- Concurrency test: two simultaneous requests for same technician/time → exactly one booking succeeds.
- Cassandra/Elasticsearch/Redis-as-authority are forbidden in MVP.
