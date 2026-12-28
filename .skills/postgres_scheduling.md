# Skill: PostgreSQL transactional scheduling and concurrency validation

**Type:** Portable repository-local skill definition (markdown spec).
**Purpose:** Validate atomic claim/confirm/cancel, no-overlap constraint, idempotency, waitlist promotion, hold expiry by DB time, and concurrency winner == 1.
**Applies to:** db/schema.sql, db/postgres.py, db/seed.py, tests/unit/test_scheduler.py, tests/concurrency/test_double_booking.py (planned).

## Input
- Schema DDL, transaction code, test files, local PostgreSQL instance.

## Steps
1. Confirm partial unique index: no overlapping active bookings per technician (status in held/confirmed) on (technician_id, scheduled_at).
2. Confirm every booking mutation runs in one transaction with `SELECT ... FOR UPDATE` on the technician slot.
3. Confirm idempotency key on mutations; same key twice → identical result, no duplicate.
4. Confirm waitlist promotion is atomic inside the cancellation transaction; ranking deterministic (eligibility, wait time, location proximity).
5. Confirm hold expiry evaluated on authoritative DB `now()`; stale confirmations rejected; hold released safely to available.
6. Run concurrency test: two simultaneous requests for same technician/time → exactly one `visits` row; loser receives slot-unavailable + alternative. Repeat to confirm determinism of the count (winner may vary).
7. Confirm injectable clock fixed to Asia/Kolkata in tests.
8. Report: pass/fail per invariant + concurrency result.

## Output
Validation report: all invariants pass / specific invariant failed / concurrency count != 1 (blocking).
