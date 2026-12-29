"""Local API schedule regressions; no live PostgreSQL or provider calls."""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.api.main import app
from app.services.booking import Scheduler
from app.ui.evidence import booking_snapshot

KOLKATA = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 29, 18, 40, tzinfo=timezone.utc)  # 30 Dec, 00:10 IST
DAY = "2026-12-31"
SLOT = DAY + "T10:00:00+05:30"
NEXT_SLOT = DAY + "T11:00:00+05:30"


@pytest.fixture
def api(monkeypatch):
    scheduler = Scheduler(clock=lambda: NOW)
    monkeypatch.setattr(routes, "_mock_scheduler", scheduler)
    monkeypatch.setattr(routes, "_use_postgres", lambda: False)
    with TestClient(app) as client:
        yield client, scheduler


def claim(client, technician=2, when=SLOT, customer=9, key="mock-schedule-claim", **extra):
    response = client.post("/booking/claim", json={
        "technician_id": technician, "scheduled_at": when, "customer_id": customer,
        "idempotency_key": key, **extra,
    })
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["ok"], result
    return result


def get_schedule(client, technician=None):
    response = client.get("/schedule/tomorrow", params={} if technician is None else {"technician_id": technician})
    assert response.status_code == 200, response.text
    return response.json()


def test_empty_schedule_and_ist_day_boundary(api):
    client, scheduler = api
    assert get_schedule(client) == {"date": DAY, "timezone": "Asia/Kolkata", "visits": []}
    assert not scheduler.slots


def test_mock_schedule_reports_actual_lifecycle(api):
    client, scheduler = api
    held = claim(client, hold_minutes=10, reason="synthetic appointment")
    row, = get_schedule(client)["visits"]
    assert row == {
        "id": held["slot_id"], "customer_id": 9, "technician_id": 2,
        "scheduled_at": SLOT, "status": "held", "reason": "synthetic appointment",
    }
    assert get_schedule(client, 3)["visits"] == []
    assert get_schedule(client, 2)["visits"] == [row]
    before = booking_snapshot(scheduler)
    assert get_schedule(client)["visits"] == [row]
    assert booking_snapshot(scheduler) == before

    confirm = client.post("/booking/confirm", json={
        "technician_id":2, "scheduled_at":SLOT, "customer_id":9,
        "idempotency_key":"mock-schedule-confirm", "hold_visit_id":held["slot_id"],
    })
    assert confirm.status_code == 200 and confirm.json()["ok"]
    row, = get_schedule(client)["visits"]
    assert row["status"] == "confirmed"

    move = client.post("/booking/reschedule", json={
        "technician_id":2, "scheduled_at":SLOT, "new_scheduled_at":NEXT_SLOT,
        "customer_id":9, "visit_id":held["slot_id"], "idempotency_key":"mock-schedule-move",
    })
    assert move.status_code == 200 and move.json()["ok"]
    previous, current = get_schedule(client)["visits"]
    assert previous["id"] == held["slot_id"]
    assert previous["scheduled_at"] == SLOT and previous["status"] == "cancelled"
    assert current["scheduled_at"] == NEXT_SLOT
    assert current["id"] == move.json()["slot_id"] != previous["id"]
    assert current["status"] == "confirmed"

    cancel = client.post("/booking/cancel", json={
        "technician_id":2, "scheduled_at":NEXT_SLOT, "customer_id":9,
        "visit_id":current["id"], "idempotency_key":"mock-schedule-cancel",
    })
    assert cancel.status_code == 200 and cancel.json()["ok"]
    previous, current = get_schedule(client)["visits"]
    assert previous["status"] == current["status"] == "cancelled"
    assert current["customer_id"] is None


def test_ist_bounds_filter_and_order(api):
    client, scheduler = api
    before = claim(client, technician=1, when="2026-12-30T23:59:59+05:30", key="previous-day")
    start = claim(client, technician=10, when="2026-12-30T18:30:00Z", key="inclusive-start")
    last = claim(client, technician=2, when=DAY+"T23:59:59+05:30", key="last-second")
    middle = claim(client, technician=2, when=SLOT, key="earlier-tech-2")
    next_day = claim(client, technician=1, when="2026-12-31T18:30:00Z", key="exclusive-end")
    rows = get_schedule(client)["visits"]
    assert [r["id"] for r in rows] == [middle["slot_id"], last["slot_id"], start["slot_id"]]
    assert all(r["id"] not in {before["slot_id"], next_day["slot_id"]} for r in rows)
    assert rows[2]["scheduled_at"] == DAY+"T00:00:00+05:30"
    assert [r["id"] for r in get_schedule(client, 2)["visits"]] == [middle["slot_id"], last["slot_id"]]
    assert get_schedule(client, 1)["visits"] == [] and len(scheduler.slots) == 5


def test_reviewer_workspace_scheduler_is_not_exported_by_standalone_route(api):
    from app.ui.reviewer import _new_session
    client, scheduler = api
    session = _new_session()
    created = session.scheduler.claim_slot(
        "tech-77", datetime.fromisoformat(SLOT), "fixture-77", "isolated-reviewer-schedule"
    )
    assert created.ok and session.scheduler is not scheduler
    assert get_schedule(client)["visits"] == []
    own = claim(client)
    assert [row["id"] for row in get_schedule(client)["visits"]] == [own["slot_id"]]


@pytest.mark.parametrize("technician", [None, 2])
def test_existing_postgres_schedule_projection_unchanged(monkeypatch, technician):
    """SQL caller mocked: check existing query and JSON projection only."""
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    date = datetime(2026, 12, 31, 10, tzinfo=KOLKATA)
    cur.fetchall.return_value = [(123, 9, 2, date, "confirmed", "synthetic")]
    monkeypatch.setattr(routes, "_use_postgres", lambda: True)
    monkeypatch.setattr(routes, "_pg_conn", lambda: conn)
    out = routes.get_tomorrow_schedule(technician_id=technician)
    command, params = cur.execute.call_args.args
    assert "FROM visits" in command
    assert "scheduled_at >= %s AND scheduled_at < %s" in command
    assert params[1] - params[0] == timedelta(days=1)
    assert params[0].tzinfo is not None
    if technician:
        assert params[2] == technician
        assert "technician_id = %s" in command
    else:
        assert len(params) == 2
    assert out["visits"] == [{
        "id":123, "customer_id":9, "technician_id":2,
        "scheduled_at":date.isoformat(), "status":"confirmed", "reason":"synthetic",
    }]
    conn.close.assert_called_once()
