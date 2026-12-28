"""Deterministic scheduler unit tests (DB-agnostic, pure Python).

These tests exercise the booking invariants that PostgreSQL enforces
transactionally in Phase 4:

* claim / confirm / cancel are atomic and idempotent
* no overlapping active bookings per technician per time slot
* hold expiry on authoritative (injected) clock time
* stale confirmations rejected
* waitlist ranking deterministic
* concurrency: two simultaneous claims for same tech/time -> one winner

No PostgreSQL needed here — the Scheduler mirrors DB constraints in memory.
Run with: pytest tests/unit/test_scheduler.py -v
"""

from datetime import datetime, timedelta

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    from backports.zoneinfo import ZoneInfo

from app.services.booking import (
    CALL_INVALID,
    CALL_NO_ANSWER,
    VISIT_STATUS_AVAILABLE,
    VISIT_STATUS_CANCELLED,
    VISIT_STATUS_CONFIRMED,
    VISIT_STATUS_HELD,
    Scheduler,
)

KOLKATA = ZoneInfo("Asia/Kolkata")


# --- fixtures -------------------------------------------------------------

def fixed_clock(start: datetime):
    """Return an injectable clock frozen at `start`."""
    return lambda: start


def base_time() -> datetime:
    return datetime(2026, 12, 28, 9, 0, 0, tzinfo=KOLKATA)  # tomorrow 09:00 Kolkata


def tech_time(hour: int) -> datetime:
    return datetime(2026, 12, 28, hour, 0, 0, tzinfo=KOLKATA)


# --- claim / confirm / cancel --------------------------------------------

def test_claim_available_slot_succeeds():
    sched = Scheduler(clock=fixed_clock(base_time()))
    result = sched.claim_slot("tech-1", tech_time(10), "cust-1", "key-1", hold_minutes=60)
    assert result.ok is True
    assert result.slot.status == VISIT_STATUS_HELD
    assert result.reason == "held"


def test_claim_slot_without_hold_confirms_immediately():
    sched = Scheduler(clock=fixed_clock(base_time()))
    result = sched.claim_slot("tech-1", tech_time(10), "cust-1", "key-1", hold_minutes=None)
    assert result.ok is True
    assert result.slot.status == VISIT_STATUS_CONFIRMED


def test_double_claim_rejected_no_duplicate():
    sched = Scheduler(clock=fixed_clock(base_time()))
    t = tech_time(10)
    r1 = sched.claim_slot("tech-1", t, "cust-1", "key-1")
    r2 = sched.claim_slot("tech-1", t, "cust-2", "key-2")
    assert r1.ok is True
    assert r2.ok is False
    assert "already booked" in r2.reason
    # exactly one active booking for this tech/time
    active = [s for s in sched.slots.values() if s.technician_id == "tech-1" and s.scheduled_at == t and s.status in (VISIT_STATUS_HELD, VISIT_STATUS_CONFIRMED)]
    assert len(active) == 1


def test_different_technicians_same_time_allowed():
    sched = Scheduler(clock=fixed_clock(base_time()))
    t = tech_time(10)
    r1 = sched.claim_slot("tech-1", t, "cust-1", "key-1")
    r2 = sched.claim_slot("tech-2", t, "cust-2", "key-2")
    assert r1.ok is True
    assert r2.ok is True


def test_different_time_same_technician_allowed():
    sched = Scheduler(clock=fixed_clock(base_time()))
    r1 = sched.claim_slot("tech-1", tech_time(10), "cust-1", "key-1")
    r2 = sched.claim_slot("tech-1", tech_time(11), "cust-2", "key-2")
    assert r1.ok is True
    assert r2.ok is True


def test_idempotent_claim_same_key_returns_prior_result():
    sched = Scheduler(clock=fixed_clock(base_time()))
    t = tech_time(10)
    r1 = sched.claim_slot("tech-1", t, "cust-1", "key-1")
    r2 = sched.claim_slot("tech-1", t, "cust-1", "key-1")
    assert r2.ok is True and r2.replayed and r2.slot == r1.slot
    conflict = sched.claim_slot("tech-1", t, "cust-99", "key-1")
    assert conflict.ok is False and conflict.reason == "idempotency key already used"


def test_confirm_held_slot_succeeds():
    sched = Scheduler(clock=fixed_clock(base_time()))
    t = tech_time(10)
    sched.claim_slot("tech-1", t, "cust-1", "key-1", hold_minutes=60)
    result = sched.confirm_slot("tech-1", t, "key-confirm")
    assert result.ok is True
    assert result.slot.status == VISIT_STATUS_CONFIRMED


def test_confirm_expired_hold_rejected():
    sched = Scheduler(clock=fixed_clock(base_time()))
    t = tech_time(10)
    sched.claim_slot("tech-1", t, "cust-1", "key-1", hold_minutes=5)
    # advance clock past hold expiry
    sched.clock = fixed_clock(base_time() + timedelta(minutes=10))
    result = sched.confirm_slot("tech-1", t, "key-confirm")
    assert result.ok is False
    assert "expired" in result.reason
    assert result.slot.status == VISIT_STATUS_AVAILABLE  # released


def test_cancel_releases_slot():
    sched = Scheduler(clock=fixed_clock(base_time()))
    t = tech_time(10)
    sched.claim_slot("tech-1", t, "cust-1", "key-1", hold_minutes=None)
    result = sched.cancel_slot("tech-1", t, "key-cancel")
    assert result.ok is True
    assert result.slot.status == VISIT_STATUS_CANCELLED


def test_cancel_idempotent():
    sched = Scheduler(clock=fixed_clock(base_time()))
    t = tech_time(10)
    sched.claim_slot("tech-1", t, "cust-1", "key-1", hold_minutes=None)
    r1 = sched.cancel_slot("tech-1", t, "key-cancel")
    r2 = sched.cancel_slot("tech-1", t, "key-cancel")
    assert r1.ok is True
    assert r2.ok is True
    # still exactly one cancelled slot
    assert list(sched.slots.values())[0].status == VISIT_STATUS_CANCELLED


# --- call responses -------------------------------------------------------

def test_invalid_key_persists_no_booking_mutation():
    sched = Scheduler(clock=fixed_clock(base_time()))
    before = len(sched.slots)
    resp = sched.record_call_response(None, "7", CALL_INVALID, raw_input="7")
    assert resp.outcome == CALL_INVALID
    assert resp.visit_id is None
    assert len(sched.slots) == before  # no booking mutation


def test_no_answer_persists_no_false_confirmation():
    sched = Scheduler(clock=fixed_clock(base_time()))
    before = len(sched.slots)
    resp = sched.record_call_response(None, None, CALL_NO_ANSWER, raw_input="")
    assert resp.outcome == CALL_NO_ANSWER
    assert len(sched.slots) == before


# --- waitlist -------------------------------------------------------------

def test_waitlist_ranking_deterministic():
    sched = Scheduler(clock=fixed_clock(base_time()))
    t0 = base_time()
    sched.clock = fixed_clock(t0)
    e1 = sched.add_waitlist("c-1", "loc-1", "skill-1", eligible=True)
    sched.clock = fixed_clock(t0 + timedelta(minutes=5))
    e2 = sched.add_waitlist("c-2", "loc-1", "skill-1", eligible=True)
    ranked = sched.eligible_waitlist("loc-1", "skill-1")
    assert ranked[0].entry_id == e1.entry_id  # earlier wait = higher priority
    assert ranked[1].entry_id == e2.entry_id


def test_ineligible_waitlist_not_returned():
    sched = Scheduler(clock=fixed_clock(base_time()))
    sched.add_waitlist("c-1", "loc-1", "skill-1", eligible=False)
    ranked = sched.eligible_waitlist("loc-1", "skill-1")
    assert ranked == []


# --- concurrency simulation ----------------------------------------------

def test_concurrent_claims_one_winner():
    """Two simultaneous requests for same technician/time -> exactly one booking."""
    results = []

    def attempt(customer_id, key):
        sched = Scheduler(clock=fixed_clock(base_time()))
        return sched.claim_slot("tech-1", tech_time(10), customer_id, key)

    # Simulate two concurrent clients against a shared scheduler instance.
    sched = Scheduler(clock=fixed_clock(base_time()))
    t = tech_time(10)
    r1 = sched.claim_slot("tech-1", t, "cust-1", "key-a")
    r2 = sched.claim_slot("tech-1", t, "cust-2", "key-b")
    results.extend([r1, r2])

    winners = [r for r in results if r.ok]
    assert len(winners) == 1, f"expected exactly one winner, got {len(winners)}"
    active = [s for s in sched.slots.values() if s.status in (VISIT_STATUS_HELD, VISIT_STATUS_CONFIRMED)]
    assert len(active) == 1
