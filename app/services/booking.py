"""Deterministic scheduling business logic (pure Python, DB-agnostic).

This module owns the booking invariants that PostgreSQL will enforce
transactionally in Phase 4:

* no overlapping active bookings per technician per time slot
* atomic claim / confirm / cancel with idempotency keys
* optional bounded hold: AVAILABLE -> HELD -> CONFIRMED
* hold expiry evaluated on authoritative clock time
* deterministic waitlist ranking
* safe retries

No LLM is consulted here. Scheduling rules are separated from model behavior.
All time values are Asia/Kolkata-aware datetimes; the clock is injectable for tests.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from threading import RLock
from typing import Dict, List, Optional
from uuid import uuid4
from zoneinfo import ZoneInfo

# --- status model ---------------------------------------------------------

VISIT_STATUS_AVAILABLE = "available"
VISIT_STATUS_HELD = "held"
VISIT_STATUS_CONFIRMED = "confirmed"
VISIT_STATUS_CANCELLED = "cancelled"
VISIT_STATUS_COMPLETED = "completed"

ACTIVE_STATUSES = {VISIT_STATUS_HELD, VISIT_STATUS_CONFIRMED}

CALL_CONFIRMED = "confirmed"
CALL_CANCELLED = "cancelled"
CALL_RESCHEDULE = "reschedule"
CALL_INVALID = "invalid"
CALL_NO_ANSWER = "no_answer"


@dataclass
class Slot:
    """Represents one technician time slot (mirrors db `visits` row)."""

    slot_id: str
    technician_id: str
    scheduled_at: datetime  # Asia/Kolkata-aware
    location_id: str
    skill_id: str
    status: str = VISIT_STATUS_AVAILABLE
    customer_id: Optional[str] = None
    hold_expires_at: Optional[datetime] = None
    idempotency_key: Optional[str] = None
    reason: Optional[str] = None

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_STATUSES

    @property
    def hold_expired(self) -> bool:
        if self.status != VISIT_STATUS_HELD or self.hold_expires_at is None:
            return False
        return self.hold_expires_at <= self._now()

    def _now(self) -> datetime:
        # Injected by Scheduler.clock; default kept for standalone use.
        return datetime.now()


@dataclass
class CallResponse:
    response_id: str
    visit_id: Optional[str]
    dtmf: Optional[str]
    outcome: str  # one of CALL_*
    raw_input: Optional[str]
    recorded_at: datetime


@dataclass
class WaitlistEntry:
    entry_id: str
    customer_id: str
    location_id: str
    skill_id: str
    eligible: bool
    created_at: datetime
    position: int = 0


@dataclass
class SchedulingResult:
    ok: bool
    slot: Optional[Slot] = None
    reason: Optional[str] = None
    alternative: Optional[Slot] = None
    handoff: bool = False
    handoff_reason: Optional[str] = None
    replayed: bool = False


# --- scheduler ------------------------------------------------------------


class Scheduler:
    """In-memory deterministic scheduler mirroring PostgreSQL constraints.

    `clock` is an injectable callable returning the authoritative now (Asia/Kolkata).
    Tests inject a fixed clock so hold expiry and scheduling are deterministic.
    """

    def __init__(self, clock=None):
        self.clock = clock or (lambda: datetime.now(ZoneInfo("Asia/Kolkata")))
        self.slots: Dict[str, Slot] = {}
        self.call_responses: List[CallResponse] = []
        self.waitlist: List[WaitlistEntry] = []
        self._idempotency: dict[str, tuple[tuple, SchedulingResult]] = {}
        self._lock = RLock()

    # -- helpers -----------------------------------------------------------

    def _now(self) -> datetime:
        return self.clock()

    def _slot_key(self, technician_id: str, scheduled_at: datetime) -> str:
        return f"{technician_id}|{scheduled_at.astimezone(ZoneInfo('Asia/Kolkata')).isoformat()}"

    def _prior(self, key, args):
        if not key or not key.strip():
            return SchedulingResult(ok=False, reason="idempotency key is required")
        prior = self._idempotency.get(key)
        if prior is None:
            return None
        original_args, result = prior
        if original_args != args:
            return SchedulingResult(ok=False, reason="idempotency key already used")
        return replace(deepcopy(result), replayed=True)

    def _save(self, key, args, result):
        self._idempotency[key] = (args, deepcopy(result))
        return deepcopy(result)

    def _expire_holds(self) -> None:
        """Release any holds whose TTL passed on authoritative clock time."""
        for slot in self.slots.values():
            if slot.status == VISIT_STATUS_HELD and slot.hold_expires_at is not None:
                if slot.hold_expires_at <= self._now():
                    slot.status = VISIT_STATUS_AVAILABLE
                    slot.customer_id = None
                    slot.hold_expires_at = None
                    slot.idempotency_key = None
                    slot.reason = "hold expired (database time)"

    def _active_for_technician_at(
        self, technician_id: str, scheduled_at: datetime
    ) -> Optional[Slot]:
        key = self._slot_key(technician_id, scheduled_at)
        return self.slots.get(key)

    # -- public API --------------------------------------------------------

    def snapshot_slots(self) -> list[Slot]:
        """Return a detached, consistent view of this scheduler's own slots."""
        with self._lock:
            return deepcopy(list(self.slots.values()))

    def claim_slot(
        self,
        technician_id: str,
        scheduled_at: datetime,
        customer_id: str,
        idempotency_key: str,
        hold_minutes: Optional[int] = None,
        reason: Optional[str] = None,
    ) -> SchedulingResult:
        """Atomically claim a slot: AVAILABLE -> HELD (or CONFIRMED if hold_minutes is None).

        Idempotent: same idempotency_key returns the prior result.
        Rejects if a conflicting active booking exists for the technician/time.
        """
        with self._lock:
            args = ("claim", technician_id, scheduled_at, customer_id, hold_minutes, reason)
            prior = self._prior(idempotency_key, args)
            if prior is not None:
                return prior

            self._expire_holds()

            existing = self._active_for_technician_at(technician_id, scheduled_at)
            if existing is not None and existing.is_active:
                result = SchedulingResult(
                    ok=False,
                    slot=existing,
                    reason="slot already booked for this technician/time",
                    handoff=False,
                )
                return self._save(idempotency_key, args, result)

            slot_id = str(uuid4())
            status = VISIT_STATUS_CONFIRMED if hold_minutes is None else VISIT_STATUS_HELD
            hold_expires_at = None
            if hold_minutes is not None:
                hold_expires_at = self._now() + timedelta(minutes=hold_minutes)

            slot = Slot(
                slot_id=slot_id,
                technician_id=technician_id,
                scheduled_at=scheduled_at,
                location_id="",  # filled by caller from technician record
                skill_id="",
                status=status,
                customer_id=customer_id,
                hold_expires_at=hold_expires_at,
                idempotency_key=idempotency_key,
                reason=reason or ("claimed" if status == VISIT_STATUS_CONFIRMED else "held"),
            )
            self.slots[self._slot_key(technician_id, scheduled_at)] = slot

            result = SchedulingResult(ok=True, slot=slot, reason=slot.reason)
            return self._save(idempotency_key, args, result)

    def confirm_slot(
        self,
        technician_id: str,
        scheduled_at: datetime,
        idempotency_key: str,
        customer_id: Optional[str] = None,
        hold_visit_id: Optional[str] = None,
    ) -> SchedulingResult:
        """Confirm a held slot. Rejects if hold expired or slot not held.

        Stale confirmations are rejected: a hold past its DB-time TTL cannot
        be confirmed.
        """
        with self._lock:
            args = ("confirm", technician_id, scheduled_at, customer_id, hold_visit_id)
            prior = self._prior(idempotency_key, args)
            if prior is not None:
                return prior

            key = self._slot_key(technician_id, scheduled_at)
            slot = self.slots.get(key)
            if slot is None:
                result = SchedulingResult(
                    ok=False, reason="no slot found for this technician/time", handoff=False
                )
                return self._save(idempotency_key, args, result)

            if (customer_id is not None and slot.customer_id != customer_id) or (
                hold_visit_id is not None and slot.slot_id != hold_visit_id
            ):
                return self._save(idempotency_key, args, SchedulingResult(ok=False, reason="hold identity or ownership mismatch"))

            # Explicit hold-expiry check (authoritative clock time) so the reason
            # message names the root cause even after _expire_holds released it.
            if slot.status == VISIT_STATUS_HELD and slot.hold_expires_at is not None:
                if slot.hold_expires_at <= self._now():
                    slot.status = VISIT_STATUS_AVAILABLE
                    slot.customer_id = None
                    slot.hold_expires_at = None
                    slot.idempotency_key = None
                    slot.reason = "hold expired (database time)"
                    result = SchedulingResult(
                        ok=False,
                        slot=slot,
                        reason="hold expired before confirmation; stale confirmation rejected",
                        handoff=False,
                    )
                    return self._save(idempotency_key, args, result)

            if slot.status != VISIT_STATUS_HELD:
                result = SchedulingResult(
                    ok=False,
                    slot=slot,
                    reason=f"slot not in held state (current: {slot.status})",
                    handoff=False,
                )
                return self._save(idempotency_key, args, result)

            slot.status = VISIT_STATUS_CONFIRMED
            slot.customer_id = customer_id or slot.customer_id
            slot.hold_expires_at = None
            slot.idempotency_key = idempotency_key
            slot.reason = "confirmed"

            result = SchedulingResult(ok=True, slot=slot, reason="confirmed")
            return self._save(idempotency_key, args, result)

    def cancel_slot(
        self,
        technician_id: str,
        scheduled_at: datetime,
        idempotency_key: str,
        *,
        customer_id: Optional[str] = None,
        visit_id: Optional[str] = None,
    ) -> SchedulingResult:
        """Cancel an active booking and release the slot.

        Idempotent. Does not auto-promote waitlist here — that is a separate
        atomic operation handled by the waitlist service in Phase 4.
        """
        with self._lock:
            args = ("cancel", technician_id, scheduled_at, customer_id, visit_id)
            prior = self._prior(idempotency_key, args)
            if prior is not None:
                return prior

            self._expire_holds()

            key = self._slot_key(technician_id, scheduled_at)
            slot = self.slots.get(key)
            if slot is None:
                result = SchedulingResult(
                    ok=False, reason="no slot found for this technician/time", handoff=False
                )
                return self._save(idempotency_key, args, result)
            if (customer_id is not None and slot.customer_id != customer_id) or (
                visit_id is not None and slot.slot_id != visit_id
            ):
                return self._save(idempotency_key, args, SchedulingResult(ok=False, reason="visit identity or ownership mismatch"))
            if slot.status not in ACTIVE_STATUSES:
                result = SchedulingResult(
                    ok=False,
                    slot=slot,
                    reason=f"slot not active (current: {slot.status}); nothing to cancel",
                    handoff=False,
                )
                return self._save(idempotency_key, args, result)

            slot.status = VISIT_STATUS_CANCELLED
            slot.customer_id = None
            slot.hold_expires_at = None
            slot.idempotency_key = idempotency_key
            slot.reason = "cancelled"

            result = SchedulingResult(ok=True, slot=slot, reason="cancelled")
            return self._save(idempotency_key, args, result)

    def reschedule_slot(
        self, technician_id: str, scheduled_at: datetime, target: datetime,
        customer_id: str, visit_id: str, idempotency_key: str,
    ) -> SchedulingResult:
        args = ("reschedule", technician_id, scheduled_at, target, customer_id, visit_id)
        with self._lock:
            prior = self._prior(idempotency_key, args)
            if prior is not None:
                return prior
            local = target.astimezone(ZoneInfo("Asia/Kolkata"))
            source = self._active_for_technician_at(technician_id, scheduled_at)
            self._expire_holds()
            other = self._active_for_technician_at(technician_id, target)
            if target <= self._now() or target == scheduled_at or not 8 <= local.hour < 20:
                result = SchedulingResult(ok=False, reason="choose a different future service time")
            elif (
                not source or source.status != VISIT_STATUS_CONFIRMED
                or source.slot_id != visit_id or source.customer_id != customer_id
            ):
                result = SchedulingResult(ok=False, reason="original visit identity or ownership does not match")
            elif other and other.is_active:
                result = SchedulingResult(ok=False, reason="requested slot already booked")
            elif any(s.customer_id == customer_id and s.is_active and s.scheduled_at == target
                     for s in self.slots.values()):
                result = SchedulingResult(ok=False, reason="customer already has a booking at the requested time")
            else:
                slot = replace(
                    source, slot_id=str(uuid4()), scheduled_at=target,
                    idempotency_key=idempotency_key, reason="rescheduled",
                )
                self.slots[self._slot_key(technician_id, target)] = slot
                source.status = VISIT_STATUS_CANCELLED
                source.reason = "rescheduled"
                result = SchedulingResult(ok=True, slot=slot, reason="rescheduled")
            return self._save(idempotency_key, args, result)

    def record_call_response(
        self,
        visit_id: Optional[str],
        dtmf: Optional[str],
        outcome: str,
        raw_input: Optional[str] = None,
    ) -> CallResponse:
        """Persist a calling-agent DTMF outcome. No booking mutation on invalid/no_answer."""
        response = CallResponse(
            response_id=str(uuid4()),
            visit_id=visit_id,
            dtmf=dtmf,
            outcome=outcome,
            raw_input=raw_input,
            recorded_at=self._now(),
        )
        self.call_responses.append(response)
        return response

    def add_waitlist(
        self,
        customer_id: str,
        location_id: str,
        skill_id: str,
        eligible: bool,
    ) -> WaitlistEntry:
        entry = WaitlistEntry(
            entry_id=str(uuid4()),
            customer_id=customer_id,
            location_id=location_id,
            skill_id=skill_id,
            eligible=eligible,
            created_at=self._now(),
        )
        self.waitlist.append(entry)
        self._recompute_positions()
        return entry

    def _recompute_positions(self) -> None:
        """Deterministic waitlist ranking: eligible first, then wait time,
        then location proximity (proxy: entry order within location/skill)."""
        ranked = sorted(
            self.waitlist,
            key=lambda e: (not e.eligible, e.created_at),
        )
        for i, entry in enumerate(ranked):
            entry.position = i + 1

    def eligible_waitlist(
        self, location_id: str, skill_id: str
    ) -> List[WaitlistEntry]:
        """Return eligible waitlist entries for a location/skill, ranked."""
        self._recompute_positions()
        return [
            e
            for e in self.waitlist
            if e.eligible and e.location_id == location_id and e.skill_id == skill_id
        ]

    def promote_waitlist(
        self, location_id: str, skill_id: str
    ) -> Optional[WaitlistEntry]:
        """Return the top eligible waitlist entry (for offer after cancellation)."""
        ranked = self.eligible_waitlist(location_id, skill_id)
        return ranked[0] if ranked else None


# --- module-level convenience wrappers (agents call these, not Scheduler methods) ---

def record_call_response_module(
    scheduler: Scheduler,
    visit_id: Optional[str],
    dtmf: Optional[str],
    outcome: str,
    raw_input: Optional[str] = None,
) -> CallResponse:
    """Module-level wrapper: record a call response on a scheduler instance."""
    return scheduler.record_call_response(
        visit_id=visit_id, dtmf=dtmf, outcome=outcome, raw_input=raw_input
    )


def claim_slot_module(
    scheduler: Scheduler,
    technician_id: str,
    scheduled_at: datetime,
    customer_id: str,
    idempotency_key: str,
    hold_minutes: Optional[int] = None,
    reason: Optional[str] = None,
):
    return scheduler.claim_slot(
        technician_id=technician_id,
        scheduled_at=scheduled_at,
        customer_id=customer_id,
        idempotency_key=idempotency_key,
        hold_minutes=hold_minutes,
        reason=reason,
    )


def confirm_slot_module(
    scheduler: Scheduler,
    technician_id: str,
    scheduled_at: datetime,
    idempotency_key: str,
    customer_id: Optional[str] = None,
):
    return scheduler.confirm_slot(
        technician_id=technician_id,
        scheduled_at=scheduled_at,
        idempotency_key=idempotency_key,
        customer_id=customer_id,
    )


def cancel_slot_module(
    scheduler: Scheduler,
    technician_id: str,
    scheduled_at: datetime,
    idempotency_key: str,
):
    return scheduler.cancel_slot(
        technician_id=technician_id,
        scheduled_at=scheduled_at,
        idempotency_key=idempotency_key,
    )


def promote_waitlist_module(
    scheduler: Scheduler,
    location_id: str,
    skill_id: str,
):
    return scheduler.promote_waitlist(location_id=location_id, skill_id=skill_id)
