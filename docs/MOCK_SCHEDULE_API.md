# Standalone mock schedule endpoint

GET /schedule/tomorrow returns stored visits in the standalone mock booking
scheduler, with optional numeric technician_id filtering, sorted by technician
then start time.

The response follows the live endpoint shape (date, timezone, visits; each
visit has id, customer_id, technician_id, scheduled_at, status, reason). Mock
visit identities are UUIDs, whereas PostgreSQL returns numeric IDs.
Asia/Kolkata defines tomorrow at midnight, inclusive, until the next
midnight, exclusive; tests inject the mock scheduler clock. Timestamps
are serialized in IST. A booking is reflected after its actual claim,
confirmation, reschedule or cancellation. A reschedule retains its original
row as cancelled and creates a new confirmed row with a new identity.
Directly cancelled mock rows have a null customer_id; the retained source
row of a reschedule preserves its historical customer identity.

The list describes stored visit state, not all hypothetical available time
slots. The GET does not mutate bookings or expire holds; existing mutation
logic manages hold expiry. Reviewer demo sessions have separate schedulers and
are deliberately not read by this route. PostgreSQL remains the live booking
authority and the SQL query/response projection are unchanged.

Local regressions use TestClient, synthetic bookings and a fake SQL cursor;
they do not contact a live database.
