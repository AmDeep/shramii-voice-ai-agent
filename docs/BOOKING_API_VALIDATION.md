# Booking REST input contract

Applies to POST /booking/claim, /booking/confirm, /booking/cancel, and
/booking/reschedule.

| Field | Accepted format |
|---|---|
| scheduled_at, new_scheduled_at (reschedule only) | ISO-8601 datetime with an explicit UTC offset, such as 2026-12-30T10:00:00+05:30 or 2026-12-30T04:30:00Z; these identify the same slot. Asia/Kolkata is the common in-memory representation. |
| idempotency_key | A string containing at least one non-whitespace character, preserved exactly. Reuse the same value for a retry of the same payload; conflicting payloads remain business-level rejection. |
| hold_visit_id / visit_id | The positive SQL visit ID returned in PostgreSQL mode (numeric string accepted) or the canonical UUID returned by the mock scheduler. Confirm/reschedule require the identity; cancel retains its existing optional visit ID. |

Malformed or naive timestamps, blank keys and invalid or wrong-backend IDs
return HTTP 422 before the scheduler mutation or opening a PostgreSQL
connection. Equivalent timezone representations reach the same canonical
timestamp. No changes are made to SQL transaction logic, canonical booking
ownership, the partial unique active-slot index, or cancellation semantics.

The backend still rejects validly formatted but stale, unowned or conflicting
requests according to the existing booking logic. Do not interpret HTTP 200
alone as confirmation; check ok and status.

Regression tests in tests/unit/test_booking_api_validation.py exercise
local mock booking mutations, replay/conflict, input rejection and mocked
PostgreSQL dispatch. Hosted database behavior is not established by the
mocked dispatch tests.
