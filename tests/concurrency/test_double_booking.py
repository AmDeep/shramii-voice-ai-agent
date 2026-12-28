"""Concurrency test: two simultaneous requests for the same technician/time;
exactly one booking must succeed (R20, E05).

Uses threads to simulate concurrent claims against the same in-memory Scheduler
instance. The partial unique index equivalent (active statuses per tech/time)
ensures only one claim wins.
"""

from __future__ import annotations

import threading
from datetime import datetime

from zoneinfo import ZoneInfo

from app.services.booking import (
    Scheduler,
    VISIT_STATUS_HELD,
    VISIT_STATUS_CONFIRMED,
    claim_slot_module as claim_slot,
)

KOLKATA = ZoneInfo("Asia/Kolkata")


def _fixed_clock(start: datetime):
    return lambda: start


def test_concurrent_claims_one_winner():
    """Two threads claim the same technician/time; exactly one succeeds."""
    base = datetime(2026, 12, 28, 9, 0, 0, tzinfo=KOLKATA)
    t = datetime(2026, 12, 28, 10, 0, 0, tzinfo=KOLKATA)

    sched = Scheduler(clock=_fixed_clock(base))
    results = []
    lock = threading.Lock()

    def claim(customer_id: str, key: str):
        result = claim_slot(
            scheduler=sched,
            technician_id="tech-1",
            scheduled_at=t,
            customer_id=customer_id,
            idempotency_key=key,
            hold_minutes=60,
        )
        with lock:
            results.append(result)

    t1 = threading.Thread(target=claim, args=("cust-1", "key-conc-1"))
    t2 = threading.Thread(target=claim, args=("cust-2", "key-conc-2"))

    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Exactly one claim succeeded
    successes = [r for r in results if r.ok]
    failures = [r for r in results if not r.ok]
    assert len(successes) == 1, f"Expected 1 success, got {len(successes)}: {results}"
    assert len(failures) == 1, f"Expected 1 failure, got {len(failures)}: {results}"

    # The winning slot is active (held or confirmed)
    winner = successes[0]
    assert winner.slot.status in (VISIT_STATUS_HELD, VISIT_STATUS_CONFIRMED)

    # Exactly one active booking on this tech/time
    active = [
        s for s in sched.slots.values()
        if s.technician_id == "tech-1" and s.scheduled_at == t
        and s.status in (VISIT_STATUS_HELD, VISIT_STATUS_CONFIRMED)
    ]
    assert len(active) == 1
