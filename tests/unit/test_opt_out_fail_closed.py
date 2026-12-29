"""Offline regression for issue #1: confirmation requires persistence."""
import importlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.schemas.responses import OptOutOut
from app.services import guardrails
from app.services.booking import Scheduler
from app.ui.evidence import booking_snapshot

graph_module = importlib.import_module("app.workflow.graph")
information_module = importlib.import_module("app.agents.information_agent")


@pytest.fixture(autouse=True)
def isolated_opt_out_stores(monkeypatch):
    monkeypatch.setattr(guardrails, "opt_out_store", guardrails.OptOutStore())
    if hasattr(guardrails, "_pending_opt_outs"):
        monkeypatch.setattr(guardrails, "_pending_opt_outs", set())


def _booked_scheduler(customer):
    now = datetime(2026, 12, 29, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    scheduled = now + timedelta(hours=1)
    scheduler = Scheduler(clock=lambda: now)
    claim = scheduler.claim_slot("tech-1", scheduled, customer, "issue1-claim")
    assert claim.ok
    assert claim.slot.status == "confirmed"
    return scheduler


def _state(customer_id="synthetic-opt-1"):
    return {
        "session_id": "issue1-synthetic-session",
        "channel": "text",
        "raw_message": "Do not call me again",
        "customer_id": customer_id,
        "turn": 0,
    }


def _assert_not_confirmed(result):
    assert result.get("opt_out_processed") is False
    assert result.get("opt_out") is False
    assert result.get("handoff") is True
    assert result.get("abstained") is True
    assert result.get("contact_suppressed") is True
    assert not result.get("_booking_mutated")
    assert "could not be confirmed" in result["error"].lower()


@pytest.mark.parametrize("path", ["information", "fallback", "langgraph"])
@pytest.mark.parametrize("failure", ["not_found", "database_failure"])
def test_each_opt_out_path_does_not_lie_and_keeps_contact_blocked(monkeypatch, path, failure):
    customer = "synthetic-opt-1"

    def fake_record(*, customer_id, reason):
        if failure == "database_failure":
            raise ConnectionError("synthetic private connection details")
        return OptOutOut(customer_id=customer_id, opt_out=False, suppressed=False, reason="customer not found")

    monkeypatch.setattr(guardrails, "record_opt_out", fake_record)
    monkeypatch.setattr(information_module, "record_opt_out", fake_record, raising=False)
    monkeypatch.setattr(graph_module, "record_opt_out", fake_record, raising=False)
    scheduler = _booked_scheduler(customer)
    before = booking_snapshot(scheduler)

    if path == "information":
        result = information_module.information_agent(_state(customer))
    elif path == "fallback":
        result = graph_module._mock_opt_out_agent(_state(customer))
    else:
        def route_to_opt_out(state, *, conn=None):
            state["opt_out_request"] = True
            return state
        monkeypatch.setattr(graph_module, "ia_node", route_to_opt_out)
        result = graph_module.ShramiiGraph(scheduler=scheduler, use_postgres=False).run(_state(customer))

    _assert_not_confirmed(result)
    assert "synthetic private" not in result["error"]
    assert booking_snapshot(scheduler) == before

    app_graph = graph_module.ShramiiGraph(scheduler=scheduler, use_postgres=False)
    recorded = len(scheduler.call_responses)
    next_call = app_graph.run({
        "session_id": "another-synthetic-session",
        "channel": "call",
        "customer_id": customer,
        "call_response": {"dtmf": "1"},
    })
    assert next_call.get("contact_suppressed") is True
    assert next_call.get("opt_out") is False
    assert len(scheduler.call_responses) == recorded
    assert booking_snapshot(scheduler) == before


@pytest.mark.parametrize("customer_id", [None, "", "   "])
def test_missing_identity_not_recorded_against_session_or_empty_key(customer_id):
    result = information_module.information_agent(_state(customer_id))
    _assert_not_confirmed(result)
    assert guardrails.opt_out_store.opt_outs == {}


def test_valid_opt_out_confirms_preserves_bookings_and_suppresses_next_call():
    customer = "synthetic-valid-opt-out"
    scheduler = _booked_scheduler(customer)
    app_graph = graph_module.ShramiiGraph(scheduler=scheduler, use_postgres=False)
    before = booking_snapshot(scheduler)
    result = app_graph.run(_state(customer))
    assert result.get("opt_out_processed") is True
    assert result.get("opt_out") is True
    assert result.get("handoff") is False
    assert guardrails.check_opt_out(customer)
    recorded = len(scheduler.call_responses)
    blocked = app_graph.run({
        "session_id": "another-synthetic-session", "channel": "call",
        "customer_id": customer, "call_response": {"dtmf": "1"},
    })
    assert blocked.get("opt_out") is True
    assert len(scheduler.call_responses) == recorded
    assert booking_snapshot(scheduler) == before


@pytest.mark.parametrize("customer_id", ["not-a-number", "0", "-2", ""])
def test_live_invalid_identity_does_not_claim_confirmation(monkeypatch, customer_id):
    monkeypatch.setattr(guardrails, "mock_mode", lambda: False)
    postgres = importlib.import_module("db.postgres")

    def no_db():
        pytest.fail("invalid identity should not open a database connection")

    monkeypatch.setattr(postgres, "get_connection", no_db)
    result = information_module.information_agent(_state(customer_id))
    _assert_not_confirmed(result)


def test_live_database_failure_keeps_pending_suppression_even_after_read_recovers(monkeypatch):
    monkeypatch.setattr(guardrails, "mock_mode", lambda: False)
    postgres = importlib.import_module("db.postgres")
    customer = "401"

    def fail():
        raise ConnectionError("synthetic private connection details")

    monkeypatch.setattr(postgres, "get_connection", fail)
    result = information_module.information_agent(_state(customer))
    _assert_not_confirmed(result)

    def recovered_but_not_persisted():
        pytest.fail("a pending opt-out should block before another contact")

    monkeypatch.setattr(postgres, "get_connection", recovered_but_not_persisted)
    assert guardrails.check_opt_out(customer)
    assert guardrails.check_opt_out("0401")


@pytest.mark.parametrize("rowcount, saved", [(1, True), (0, False)])
def test_live_opt_out_confirmed_only_after_mock_sql_update(monkeypatch, rowcount, saved):
    monkeypatch.setattr(guardrails, "mock_mode", lambda: False)
    postgres = importlib.import_module("db.postgres")
    from unittest.mock import MagicMock
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.rowcount = rowcount
    monkeypatch.setattr(postgres, "get_connection", lambda: connection)
    result = information_module.information_agent(_state("123"))
    assert result["opt_out_processed"] is saved
    assert result["opt_out"] is saved
    cursor.execute.assert_called_once_with("UPDATE customers SET opt_out = TRUE WHERE id = %s", (123,))
    if not saved:
        _assert_not_confirmed(result)
