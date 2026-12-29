"""Offline booking REST validation; no live database or provider."""
from datetime import datetime
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.api.main import app
from app.services.booking import Scheduler
from app.ui.evidence import booking_snapshot

KOLKATA = ZoneInfo("Asia/Kolkata")
SOURCE = "2026-12-30T10:00:00+05:30"
SOURCE_UTC = "2026-12-30T04:30:00Z"
TARGET = "2026-12-30T11:00:00+05:30"
TARGET_UTC = "2026-12-30T05:30:00Z"
UUID = "691638de-a810-4ecf-af52-a7254477b972"
OPERATIONS = ("claim", "confirm", "cancel", "reschedule")


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def scheduler(monkeypatch):
    engine = Scheduler(clock=lambda: datetime(2026, 12, 29, 9, tzinfo=KOLKATA))
    monkeypatch.setattr(routes, "_mock_scheduler", engine)
    return engine


def payload(operation, live=False):
    value = {
        "technician_id": 1, "customer_id": 42,
        "scheduled_at": SOURCE, "idempotency_key": "request-issue3",
    }
    if operation == "confirm":
        value["hold_visit_id"] = 123 if live else UUID
    if operation in ("cancel", "reschedule"):
        value["visit_id"] = 123 if live else UUID
    if operation == "reschedule":
        value["new_scheduled_at"] = TARGET
    return value


@pytest.mark.parametrize("live", [False, True])
@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("bad", ["2026-12-30T10:00:00", "not-a-date", 1790000000, True])
def test_invalid_timestamp_rejected_before_backend(client, scheduler, monkeypatch, live, operation, bad):
    monkeypatch.setattr(routes, "_use_postgres", lambda: live)
    no_db = MagicMock(side_effect=AssertionError("invalid input reached PostgreSQL"))
    monkeypatch.setattr(routes, "_pg_conn", no_db)
    monkeypatch.setattr(routes, "get_connection", no_db)
    before = booking_snapshot(scheduler)
    request = {**payload(operation, live), "scheduled_at": bad}
    response = client.post(f"/booking/{operation}", json=request)
    assert response.status_code == 422
    assert booking_snapshot(scheduler) == before
    assert not scheduler._idempotency
    no_db.assert_not_called()


@pytest.mark.parametrize("live", [False, True])
@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("bad", ["", " \t ", 7])
def test_invalid_key_rejected_before_backend(client, scheduler, monkeypatch, live, operation, bad):
    monkeypatch.setattr(routes, "_use_postgres", lambda: live)
    no_db = MagicMock(side_effect=AssertionError("invalid key reached PostgreSQL"))
    monkeypatch.setattr(routes, "_pg_conn", no_db)
    monkeypatch.setattr(routes, "get_connection", no_db)
    request = {**payload(operation, live), "idempotency_key": bad}
    response = client.post(f"/booking/{operation}", json=request)
    assert response.status_code == 422
    assert not scheduler.slots
    assert not scheduler._idempotency
    no_db.assert_not_called()


@pytest.mark.parametrize("live", [False, True])
@pytest.mark.parametrize("operation", ["confirm", "cancel", "reschedule"])
@pytest.mark.parametrize("bad", ["bad-visit", "", "   ", 0, -1, True])
def test_invalid_visit_identity_rejected_before_backend(client, scheduler, monkeypatch, live, operation, bad):
    monkeypatch.setattr(routes, "_use_postgres", lambda: live)
    no_db = MagicMock(side_effect=AssertionError("invalid visit id reached PostgreSQL"))
    monkeypatch.setattr(routes, "_pg_conn", no_db)
    monkeypatch.setattr(routes, "get_connection", no_db)
    field = "hold_visit_id" if operation == "confirm" else "visit_id"
    request = {**payload(operation, live), field: bad}
    response = client.post(f"/booking/{operation}", json=request)
    assert response.status_code == 422
    assert not scheduler.slots
    assert not scheduler._idempotency
    no_db.assert_not_called()


@pytest.mark.parametrize("live", [False, True])
def test_reschedule_target_requires_explicit_timezone(client, scheduler, monkeypatch, live):
    monkeypatch.setattr(routes, "_use_postgres", lambda: live)
    no_db = MagicMock(side_effect=AssertionError("invalid target reached PostgreSQL"))
    monkeypatch.setattr(routes, "get_connection", no_db)
    response = client.post("/booking/reschedule", json={
        **payload("reschedule", live), "new_scheduled_at": "2026-12-30T11:00:00",
    })
    assert response.status_code == 422
    assert not scheduler._idempotency
    no_db.assert_not_called()


@pytest.mark.parametrize("operation", ["confirm", "cancel", "reschedule"])
@pytest.mark.parametrize("live, wrong", [(False, 123), (True, UUID)])
def test_mode_specific_visit_identity_rejected_before_backend(client, scheduler, monkeypatch, operation, live, wrong):
    monkeypatch.setattr(routes, "_use_postgres", lambda: live)
    no_db = MagicMock(side_effect=AssertionError("wrong backend id reached PostgreSQL"))
    monkeypatch.setattr(routes, "_pg_conn", no_db)
    monkeypatch.setattr(routes, "get_connection", no_db)
    field = "hold_visit_id" if operation == "confirm" else "visit_id"
    result = client.post(f"/booking/{operation}", json={**payload(operation, live), field: wrong})
    assert result.status_code == 422
    assert not scheduler._idempotency
    no_db.assert_not_called()


def test_mock_valid_replay_offset_equivalence_and_conflicts_preserve_booking(client, scheduler, monkeypatch):
    monkeypatch.setattr(routes, "_use_postgres", lambda: False)

    def post(operation, body):
        response = client.post(f"/booking/{operation}", json=body)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["ok"], result
        return result

    claim = {**payload("claim"), "hold_minutes": 5}
    first = post("claim", claim)
    assert first["status"] == "held"
    assert post("claim", {**claim, "scheduled_at": SOURCE_UTC})["slot_id"] == first["slot_id"]
    snapshot = booking_snapshot(scheduler)
    conflicting = client.post("/booking/claim", json={**claim, "customer_id": 99}).json()
    assert not conflicting["ok"]
    assert booking_snapshot(scheduler) == snapshot

    confirm = {
        **payload("confirm"), "hold_visit_id": first["slot_id"],
        "idempotency_key": "confirm-issue3",
    }
    assert post("confirm", confirm)["status"] == "confirmed"
    assert post("confirm", {**confirm, "scheduled_at": SOURCE_UTC})["slot_id"] == first["slot_id"]

    move = {**payload("reschedule"), "visit_id": first["slot_id"], "idempotency_key": "move-issue3"}
    moved = post("reschedule", move)
    moved_replay = post("reschedule", {**move, "scheduled_at": SOURCE_UTC, "new_scheduled_at": TARGET_UTC})
    assert moved_replay["slot_id"] == moved["slot_id"]
    assert moved_replay["replayed"] is True
    snapshot = booking_snapshot(scheduler)
    invalid = client.post("/booking/cancel", json={
        **payload("cancel"), "visit_id": moved["slot_id"], "scheduled_at": "2026-12-30T11:00:00",
    })
    assert invalid.status_code == 422
    assert booking_snapshot(scheduler) == snapshot

    cancel = {
        **payload("cancel"), "visit_id": moved["slot_id"],
        "scheduled_at": TARGET, "idempotency_key": "cancel-issue3",
    }
    assert post("cancel", cancel)["status"] == "cancelled"
    assert post("cancel", {**cancel, "scheduled_at": TARGET_UTC})["status"] == "cancelled"


@pytest.mark.parametrize("operation", OPERATIONS)
def test_postgres_route_forwards_normalized_timestamp_and_exact_key(client, monkeypatch, operation):
    """Synthetic backend spy only; actual PostgreSQL is not contacted."""
    import inspect
    monkeypatch.setattr(routes, "_use_postgres", lambda: True)
    conn = MagicMock()
    monkeypatch.setattr(routes, "_pg_conn", lambda: conn)
    monkeypatch.setattr(routes, "get_connection", lambda: conn)
    calls = []
    original = getattr(routes, f"{operation}_slot_postgres")

    def capture(*args, **kwargs):
        calls.append(inspect.signature(original).bind(*args, **kwargs).arguments)
        return {"ok": True, "status": "synthetic"}

    monkeypatch.setattr(routes, f"{operation}_slot_postgres", capture)
    body = {**payload(operation, True), "idempotency_key": "  valid-exact-key  "}
    response = client.post(f"/booking/{operation}", json=body)
    assert response.status_code == 200
    variant = {**body, "scheduled_at": SOURCE_UTC}
    if operation == "reschedule":
        variant["new_scheduled_at"] = TARGET_UTC
    assert client.post(f"/booking/{operation}", json=variant).status_code == 200
    assert len(calls) == 2
    assert isinstance(calls[0]["scheduled_at"], datetime)
    assert calls[0]["scheduled_at"] == calls[1]["scheduled_at"]
    assert calls[0]["idempotency_key"] == "  valid-exact-key  "
    if operation == "reschedule":
        assert calls[0]["new_scheduled_at"] == calls[1]["new_scheduled_at"]
