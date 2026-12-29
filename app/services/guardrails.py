"""Guardrails: safety rules, opt-out suppression, abstention policy.

Implements docs/GUARDRAILS.md:
- Burning smell / gas smell / water leak -> safety guidance + urgent handoff; never repair instructions.
- Opt-out (E08) -> persist opt_out, suppress all subsequent simulated contact.
- Abstention -> no answer without retrieved evidence; no fabricated prices.
- No model confidence guarantees anywhere.
"""

from __future__ import annotations

from contextlib import closing
from typing import Optional

from app.config import mock_mode
from app.schemas.responses import OptOutOut
from app.workflow.state import GraphState

# Safety keywords (Hindi + English)
_BURNING_KEYWORDS = [
    "burning", "धुआं", "धुआँ", "जलने की गंध", "smoke", "spark",
    "जल रहा", "जल रही", "आग",
]
_GAS_KEYWORDS = ["smell gas", "gas smell", "gas leak", "गैस की गंध", "गैस लीक"]
_WATER_LEAK_KEYWORDS = ["water leak", "पानी लीक", "leaking water"]

# Safety guidance (never repair instructions, never medical advice)
_BURNING_GUIDANCE = (
    "Switch off the appliance at the mains immediately. Stop using it. "
    "Keep children away. Request an urgent technician visit. "
    "Do not open or repair it yourself."
)
_GAS_GUIDANCE = (
    "Evacuate the area immediately. Do not operate electrical switches. "
    "Do not light flames. Request urgent assistance."
)
_WATER_LEAK_GUIDANCE = (
    "Switch off power at the mains. Keep electronics away from water. "
    "Request an urgent technician visit."
)


def check_safety(text: str) -> Optional[dict]:
    """Check input for safety-triggering content.

    Returns a dict with guidance + handoff info if a safety trigger is found,
    else None.
    """
    text_lower = text.lower()

    if any(k in text_lower for k in _GAS_KEYWORDS):
        return {
            "trigger": "gas_smell",
            "guidance": _GAS_GUIDANCE,
            "handoff": True,
            "handoff_reason": "gas smell reported — evacuate, no switches, urgent handoff",
        }
    if any(k in text_lower for k in _WATER_LEAK_KEYWORDS):
        return {
            "trigger": "water_leak",
            "guidance": _WATER_LEAK_GUIDANCE,
            "handoff": True,
            "handoff_reason": "water leak near electronics — power off + urgent handoff",
        }
    if any(k in text_lower for k in _BURNING_KEYWORDS):
        return {
            "trigger": "burning_smell",
            "guidance": _BURNING_GUIDANCE,
            "handoff": True,
            "handoff_reason": "burning smell reported — safety guidance + urgent handoff",
        }
    return None


def is_opt_out(text: str) -> bool:
    """Detect 'do not call me again' style opt-out (Hindi/English)."""
    text_lower = text.lower()
    opt_out_phrases = [
        "do not call me again",
        "stop calling",
        "बहुत फोन मत करो",
        "फोन मत करो",
        "मुझे फोन मत करना",
        "opt out",
        "opt-out",
        "no more calls",
    ]
    return any(p in text_lower for p in opt_out_phrases)


class OptOutStore:
    """In-memory opt-out store (Phase 3 mock; Phase 4 backed by MongoDB).

    Persists opt_out flags; contact suppression checks here first.
    """

    def __init__(self):
        self.opt_outs: dict[str, dict] = {}  # customer_id -> {reason, at}

    def record(self, customer_id: str, reason: Optional[str] = None) -> OptOutOut:
        self.opt_outs[customer_id] = {
            "customer_id": customer_id,
            "reason": reason,
            "opted_out_at": None,  # set by clock in Phase 4
        }
        return OptOutOut(
            customer_id=customer_id,
            opt_out=True,
            suppressed=True,
            reason=reason,
        )

    def is_suppressed(self, customer_id: str) -> bool:
        return customer_id in self.opt_outs

    def has_opted_out(self, customer_id: str) -> bool:
        return self.is_suppressed(customer_id)


# Module-level singleton (Phase 4 will inject a DB-backed store)
opt_out_store = OptOutStore()


# This is a process-local safety hold, not proof of durable persistence.
# Keep a failed or in-flight request blocked until the write is confirmed.
_pending_opt_outs: set[tuple[str, str]] = set()
_OPT_OUT_PENDING_MESSAGE = (
    "Opt-out could not be confirmed; outbound contact is blocked pending staff review."
)


def _contact_key(customer_id: str | None) -> tuple[str, str] | None:
    if not isinstance(customer_id, str) or not customer_id.strip():
        return None
    if mock_mode():
        return ("mock", customer_id)
    try:
        customer = int(customer_id)
    except (TypeError, ValueError):
        return None
    return ("live", str(customer)) if customer > 0 else None


def outbound_contact_status(customer_id: str | None) -> str:
    """Distinguish confirmed opt-out, safety block, and allowed contact."""
    key = _contact_key(customer_id)
    if key is None:
        return "blocked"
    if key[0] == "mock":
        if opt_out_store.is_suppressed(key[1]):
            return "confirmed"
        return "blocked" if key in _pending_opt_outs else "allowed"
    if key in _pending_opt_outs:
        return "blocked"
    from db.postgres import get_connection

    try:
        with closing(get_connection()) as conn, conn.cursor() as cur:
            cur.execute("SELECT opt_out FROM customers WHERE id = %s", (int(key[1]),))
            row = cur.fetchone()
    except Exception:
        return "blocked"
    if row is None or row[0] is None:
        return "blocked"
    return "confirmed" if row[0] else "allowed"


def check_opt_out(customer_id: str) -> bool:
    """Return True when outbound contact must be suppressed."""
    return outbound_contact_status(customer_id) != "allowed"


def record_opt_out(customer_id: str, reason: Optional[str] = None) -> OptOutOut:
    """Record an opt-out; success means the authoritative store confirmed it."""
    key = _contact_key(customer_id)
    if key is None:
        return OptOutOut(customer_id=customer_id or "", opt_out=False, suppressed=False, reason="customer ID required")
    _pending_opt_outs.add(key)
    if key[0] == "mock":
        out = opt_out_store.record(customer_id, reason)
    else:
        from db.postgres import get_connection

        with closing(get_connection()) as conn, conn, conn.cursor() as cur:
            cur.execute("UPDATE customers SET opt_out = TRUE WHERE id = %s", (int(key[1]),))
            saved = cur.rowcount == 1
        out = OptOutOut(customer_id=customer_id, opt_out=saved, suppressed=saved, reason=reason if saved else "customer not found")
    if out.opt_out and out.suppressed:
        _pending_opt_outs.discard(key)
    return out


def process_opt_out_request(state: GraphState) -> GraphState:
    """One terminal policy for all graph paths; never imply an unconfirmed write."""
    customer_id = state.get("customer_id")
    key = _contact_key(customer_id)
    saved = False
    if key is not None:
        _pending_opt_outs.add(key)
        try:
            out = record_opt_out(customer_id=customer_id, reason="customer requested no further simulated contact")
            saved = bool(out.opt_out and out.suppressed)
        except Exception:
            # Provider details may contain sensitive values. Never return them.
            saved = False
        if saved:
            _pending_opt_outs.discard(key)

    state["opt_out_request"] = True
    state["opt_out_processed"] = saved
    state["opt_out"] = saved
    state["contact_suppressed"] = True
    state["_booking_mutated"] = False
    state["abstained"] = True
    state["handoff"] = not saved
    state["handoff_reason"] = None if saved else "Opt-out persistence needs staff review."
    state["error"] = "simulated outbound contact suppressed" if saved else _OPT_OUT_PENDING_MESSAGE
    state["turn"] = state.get("turn", 0) + 1
    return state


__all__ = [
    "check_safety",
    "is_opt_out",
    "check_opt_out",
    "record_opt_out",
    "outbound_contact_status",
    "process_opt_out_request",
    "OptOutStore",
    "opt_out_store",
    "_BURNING_GUIDANCE",
    "_GAS_GUIDANCE",
    "_WATER_LEAK_GUIDANCE",
]
