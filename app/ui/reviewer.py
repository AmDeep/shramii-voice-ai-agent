"""Offline reviewer UI adapter for the existing workflow and simulator."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from langsmith import tracing_context
from pydantic import BaseModel, Field, model_validator

from app.config import mock_mode
from app.services.booking import Scheduler
from app.services.guardrails import opt_out_store
from app.services.reschedule import KOLKATA, is_time_only
from app.ui.evidence import booking_snapshot, graph_evidence
from app.ui.simulator import SCENARIOS, run_case
from app.workflow.graph import ShramiiGraph
from db.seed import LOCATIONS, SKILLS, TECHNICIANS, build_fixture_records

router = APIRouter(include_in_schema=False)
assets = Path(__file__).with_name("static")
Stage = Literal["message", "confirm", "cancel", "reschedule"]
KEYS = {"confirm": "1", "cancel": "2", "reschedule": "3"}
_TECHS = {f"tech-{index}": tech for index, tech in enumerate(TECHNICIANS, start=1)}
_RESCHEDULE_RETRY_REASONS = {
    "requested slot already booked",
    "customer already has a booking at the requested time",
    "choose a different future service time",
}


class Turn(BaseModel):
    kind: Stage
    source: Literal["text", "voice"] = "text"
    text: str = Field(default="", max_length=600)
    revision: int = Field(ge=0)
    request_id: UUID

    @model_validator(mode="after")
    def check_text(self):
        self.text = self.text.strip()
        if (self.kind == "message") != bool(self.text):
            raise ValueError("Provide text for a message only")
        if self.kind != "message" and self.source != "text":
            raise ValueError("Voice input requires a reviewed message")
        return self


@dataclass
class Session:
    id: UUID
    scheduler: Scheduler
    graph: ShramiiGraph
    lock: Lock = field(default_factory=Lock)
    touched: float = field(default_factory=monotonic)
    revision: int = 0
    requests: dict = field(default_factory=dict)
    clarifying: bool = False
    extraction: dict = field(default_factory=dict)
    preferred_at: datetime | None = None
    requested_day: date | None = None
    proposal: tuple[str, datetime] | None = None
    booking: tuple[str, datetime, str] | None = None
    rescheduling: bool = False

    @property
    def customer(self) -> str:
        return f"reviewer-{self.id}"


_sessions: dict[UUID, Session] = {}
_sessions_lock = Lock()


def _require_mock() -> None:
    if not mock_mode():
        raise HTTPException(503, "The reviewer workspace requires offline mock mode.")


def _new_session() -> Session:
    scheduler = Scheduler()
    records = build_fixture_records()
    for visit in records["visits"]:
        scheduler.claim_slot(
            f"tech-{visit['technician_id']}", visit["scheduled_at"], f"fixture-{visit['customer_id']}",
            visit["idempotency_key"], reason="Synthetic fixture",
        )
    for entry in records["waitlist"]:
        scheduler.add_waitlist(
            f"fixture-{entry['customer_id']}", LOCATIONS[entry["location_id"] - 1]["name"],
            SKILLS[entry["skill_id"] - 1]["name"], eligible=entry["eligible"],
        )
    return Session(uuid4(), scheduler, ShramiiGraph(scheduler=scheduler, use_postgres=False))


@contextmanager
def _session(session_id: UUID):
    _require_mock()
    with _sessions_lock:
        current = _sessions.get(session_id)
        if current is None or monotonic() - current.touched > 3600:
            raise HTTPException(404, "This demo session expired. Use Reset Demo to start again.")
        if not current.lock.acquire(blocking=False):
            raise HTTPException(409, "This session is processing another request.")
        current.touched = monotonic()
    try:
        yield current
    finally:
        current.lock.release()


def _proposal(extracted: dict, preferred: datetime | None) -> tuple[str, datetime] | None:
    if preferred is None:
        return None
    problem = str(extracted.get("appliance_problem", "")).casefold().replace("washing machine", "washing_machine")
    landmark = str(extracted.get("address_landmark", "")).casefold()
    for tech_id, tech in _TECHS.items():
        if tech["location"].casefold() in landmark and any(problem.startswith(skill + " ") or problem == skill for skill in tech["skills"]):
            return tech_id, preferred
    return None


def _slot_details(current: Session, target: tuple[str, datetime] | None) -> dict | None:
    if target is None:
        return None
    tech, time = target
    slot = current.scheduler._active_for_technician_at(tech, time)
    return {
        "technician": _TECHS[tech]["name"], "location": _TECHS[tech]["location"],
        "time": time.strftime("%d %b, %H:%M IST"),
        "status": slot.status if slot and slot.is_active else "available",
    }


def _execute(current: Session, turn: Turn) -> dict:
    now = datetime.now(KOLKATA)
    state = {
        "session_id": str(current.id), "customer_id": current.customer, "requested_at": now,
        "idempotency_key": str(turn.request_id), "channel": "text",
    }
    active = current.booking
    if turn.kind == "message":
        state["raw_message"] = turn.text
        state["voice_input"] = turn.source == "voice"
        if current.rescheduling and active is not None:
            state.update(
                call_response={"outcome": "reschedule", "visit_id": active[2]},
                technician_id=active[0], scheduled_at=active[1],
                known_day=current.requested_day,
            )
        else:
            state["preview_only"] = True
            if current.clarifying or (current.proposal and is_time_only(turn.text)):
                state.update(
                    known_details=current.extraction, known_preferred_at=current.preferred_at,
                    known_day=current.requested_day,
                )
    else:
        state["channel"] = "call"
        state["call_response"] = {"dtmf": KEYS[turn.kind]}
        target = current.proposal if turn.kind == "confirm" else active
        if target:
            state.update(technician_id=target[0], scheduled_at=target[1])
            if turn.kind != "confirm":
                state["call_response"]["visit_id"] = active[2]
        if turn.kind == "confirm" and current.proposal:
            state["extracted"] = current.extraction
            state["raw_message"] = current.extraction.get("appliance_problem", "")

    before = booking_snapshot(current.scheduler)
    activity: list[str] = []
    with tracing_context(enabled=False):
        final = current.graph.run(state, observe=activity.append)
    evidence = graph_evidence(final, activity)
    changed = booking_snapshot(current.scheduler) != before
    status = evidence["booking_status"]

    if changed and status == "confirmed" and final.get("visit_id"):
        when = final.get("new_scheduled_at") or final.get("scheduled_at")
        current.booking = (final["technician_id"], when, final["visit_id"])
        current.proposal = None
        if final.get("new_scheduled_at"):
            current.extraction = {**current.extraction, "preferred_time": when.strftime("%d %b, %H:%M IST")}
    elif changed and status == "cancelled":
        current.booking = None

    if turn.kind == "reschedule" or current.rescheduling:
        current.rescheduling = bool(active and (
            evidence["clarification"] or evidence["decision_reason"] in _RESCHEDULE_RETRY_REASONS
        ))
        current.requested_day = (
            (final.get("stated_day") or state.get("known_day")) if current.rescheduling else None
        )
    elif turn.kind == "message" and not (evidence["answer"] or evidence["opt_out"]):
        current.clarifying = bool(evidence["clarification"])
        current.extraction = (
            {
                field: final[field]
                for field in ("appliance_problem", "address_landmark", "preferred_time", "lang")
                if final.get(field)
            }
            if current.clarifying else evidence["extracted"] if not evidence["handoff"] else {}
        )
        current.preferred_at = final.get("preferred_at")
        current.requested_day = final.get("stated_day") or state.get("known_day")
        current.proposal = _proposal(current.extraction, current.preferred_at) if evidence["extracted"] else None

    if evidence["answer"]:
        reply = evidence["answer"]
    elif evidence["opt_out"]:
        reply = "Simulated outbound contact is suppressed for this session."
    elif evidence["handoff"]:
        guidance = final["error"] if final.get("abstained") and not final.get("_extraction_result") else None
        reply = " ".join(part for part in (guidance, evidence["handoff_reason"]) if part)
        if current.rescheduling:
            reply = f"{reply.rstrip('.')}. Your current visit is unchanged. Choose another time."
    elif evidence["clarification"]:
        reply = (
            "Confirm a visit before requesting a new time."
            if turn.kind == "reschedule" and active is None else evidence["clarification"]
        )
    elif changed:
        if status == "confirmed":
            label = "Visit rescheduled" if final.get("new_scheduled_at") else "Visit confirmed"
            reply = f"{label} for {current.booking[1].strftime('%d %b at %H:%M IST')}."
        else:
            reply = "Visit cancelled." if status == "cancelled" else evidence["decision_reason"]
    elif turn.kind == "message" and current.proposal:
        if _slot_details(current, current.proposal)["status"] == "available":
            reply = "I found a proposed visit. Select Confirm to request this slot."
        else:
            reply = "That slot is already booked. Choose another time."
    elif current.extraction and turn.kind == "message":
        reply = "No fixture technician matches this appliance and landmark. Try a supported service location."
    else:
        reply = evidence["decision_reason"] or "No booking changed. Share the appliance, landmark, and preferred time to request a visit."

    current.revision += 1
    return {
        **evidence, "reply": reply, "booking_changed": changed, "revision": current.revision,
        "details": current.extraction,
        "booking": _slot_details(current, current.booking[:2] if current.booking else None),
        "proposal": _slot_details(current, current.proposal), "rescheduling": current.rescheduling,
    }


@router.get("/")
def home():
    _require_mock()
    return FileResponse(assets / "index.html", headers={"Cache-Control": "no-store"})


@router.get("/demo/assets/{filename}")
def static_asset(filename: Literal["demo.css", "demo.js", "voice.js"]):
    _require_mock()
    return FileResponse(assets / filename)


@router.post("/demo/sessions", status_code=201)
def create_session():
    _require_mock()
    with _sessions_lock:
        for key, current in list(_sessions.items()):
            if monotonic() - current.touched > 3600 and not current.lock.locked():
                _sessions.pop(key)
                opt_out_store.opt_outs.pop(current.customer, None)
        if len(_sessions) >= 64:
            raise HTTPException(503, "The demo has reached its session limit.")
        current = _new_session()
        _sessions[current.id] = current
    return {"id": current.id, "revision": 0, "mode": "offline mock"}


@router.get("/demo/sessions/{session_id}/schedule")
def session_schedule(session_id: UUID, start: date | None = None, days: int = 1, technician: str | None = None):
    """Read only the existing mock session's stored visits, not invented availability."""
    with _session(session_id) as current:
        today = current.scheduler.clock().astimezone(KOLKATA).date()
        tomorrow = today + timedelta(days=1)
        first = start or tomorrow
        if days not in (1, 7) or abs((first - today).days) > 366:
            raise HTTPException(422, "Choose a day or week within one year of today.")
        if technician is not None and technician not in _TECHS:
            raise HTTPException(422, "Unknown technician.")
        end = first + timedelta(days=days)
        rows = []
        for slot in current.scheduler.snapshot_slots():
            when = slot.scheduled_at.astimezone(KOLKATA)
            if not first <= when.date() < end or (technician and technician != slot.technician_id):
                continue
            rows.append({
                "visit_id": slot.slot_id,
                "technician_id": slot.technician_id,
                "technician": _TECHS[slot.technician_id]["name"],
                "scheduled_at": when.isoformat(),
                "date": when.date(),
                "status": slot.status,
                "owned": slot.customer_id == current.customer,
            })
        rows.sort(key=lambda row: (row["scheduled_at"], row["technician_id"], row["visit_id"]))
        return {
            "timezone": "Asia/Kolkata", "today": today, "tomorrow": tomorrow,
            "start": first, "dates": [first + timedelta(days=i) for i in range(days)],
            "revision": current.revision, "rows": rows,
            "technicians": [{"id": key, "name": value["name"]} for key, value in _TECHS.items()],
        }


@router.delete("/demo/sessions/{session_id}", status_code=204)
def reset_session(session_id: UUID):
    with _session(session_id) as current, _sessions_lock:
        _sessions.pop(session_id, None)
        opt_out_store.opt_outs.pop(current.customer, None)


@router.post("/demo/sessions/{session_id}/turns")
def new_turn(session_id: UUID, turn: Turn):
    with _session(session_id) as current:
        prior = current.requests.get(turn.request_id)
        if prior is not None:
            original, response = prior
            if original == turn:
                return response
            raise HTTPException(409, "This request ID was already used for different input.")
        if turn.revision != current.revision:
            raise HTTPException(409, "This turn no longer matches the active session. Reset Demo to start again.")
        if len(current.requests) >= 100:
            raise HTTPException(409, "This demo has reached its turn limit. Use Reset Demo.")
        if turn.kind == "confirm" and current.booking and not opt_out_store.is_suppressed(current.customer):
            raise HTTPException(409, "This session already has a confirmed visit. Use Reschedule or Cancel.")
        try:
            response = _execute(current, turn)
        except Exception:
            # Retire the session if execution fails after a possible mutation.
            with _sessions_lock:
                _sessions.pop(session_id, None)
                opt_out_store.opt_outs.pop(current.customer, None)
            raise HTTPException(503, "The demo could not complete this turn. Use Reset Demo to start again.") from None
        current.requests[turn.request_id] = (turn, response)
        return response


@router.get("/demo/scenarios")
def scenario_catalog():
    _require_mock()
    return [{"id": key, "title": details[0]} for key, details in SCENARIOS.items()]


@router.post("/demo/scenarios/{scenario_id}")
def execute_scenario(scenario_id: str):
    _require_mock()
    if scenario_id not in SCENARIOS:
        raise HTTPException(404, "Unknown scenario.")
    return run_case(scenario_id)
