from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.ui import reviewer

client = TestClient(app)
REQUEST = "My refrigerator is not cooling near Durgapur Market. Tomorrow at 10 AM."
HINDI = "मेरा फ्रिज ठंडा नहीं कर रहा। मैं दुर्गापुर मार्केट के पास रहता हूं। कल सुबह 10 बजे सुविधाजनक है।"
ROMAN_HINDI = "Mera fridge thanda nahi ho raha hai. Durgapur Market ke paas mera ghar hai. Kal subah 10 baje technician chahiye."


@pytest.fixture
def session():
    response = client.post("/demo/sessions")
    assert response.status_code == 201
    session_id = response.json()["id"]
    yield session_id
    client.delete(f"/demo/sessions/{session_id}")


def send(session, kind, revision, text="", request_id=None, source="text"):
    return client.post(f"/demo/sessions/{session}/turns", json={
        "kind": kind, "revision": revision, "text": text, "request_id": request_id or str(uuid4()), "source": source,
    })


@pytest.mark.parametrize(("case", "activity", "changed"), [
    ("E01", ["calling_agent"], False),
    ("E02", ["calling_agent"], False),
    ("E03", ["calling_agent", "information_agent", "scheduling_agent"], True),
    ("E04", ["information_agent", "scheduling_agent", "human_handoff"], False),
    ("E05", ["calling_agent", "information_agent", "scheduling_agent", "human_handoff"], False),
    ("E06", ["information_agent", "human_handoff"], False),
    ("E07", ["calling_agent", "information_agent", "human_handoff"], False),
    ("E08", ["calling_agent", "information_agent", "human_handoff"], False),
])
def test_scenario_runs_original_checks(case, activity, changed):
    response = client.post(f"/demo/scenarios/{case}")
    assert response.status_code == 200
    result = response.json()
    assert result["passed"] and result["expected"] and all(check["passed"] for check in result["checks"])
    assert result["booking_changed"] is changed
    assert result["turns"][0]["activity"] == activity
    assert client.post(f"/demo/scenarios/{case}").json()["passed"]


def test_reviewer_serves_local_assets_and_refuses_live_mode(monkeypatch):
    assert "Customer conversation" in client.get("/").text
    assert client.get("/demo/assets/demo.css").status_code == 200
    assert client.get("/demo/assets/demo.js").status_code == 200
    assert client.get("/.env").status_code == 404
    monkeypatch.setenv("APP_ENV", "demo")
    monkeypatch.setenv("MOCK_MODE", "false")
    assert client.get("/").status_code == 503
    assert client.post("/demo/sessions").status_code == 503
    assert client.post("/demo/scenarios/E01").status_code == 503


def test_multiturn_clarification_confirm_reschedule_cancel(session):
    first = send(session, "message", 0, "My refrigerator is not cooling near Durgapur Market.").json()
    assert first["clarification"] and first["activity"] == ["information_agent", "clarify"]
    proposal = send(session, "message", 1, "Tomorrow at 10 AM.").json()
    assert proposal["activity"] == ["information_agent"]
    assert proposal["proposal"]["status"] == "available" and not proposal["booking_changed"]
    booked = send(session, "confirm", 2).json()
    assert booked["booking"]["status"] == "confirmed" and booked["booking_changed"]
    assert send(session, "confirm", 3).status_code == 409
    pending = send(session, "reschedule", 3).json()
    assert pending["rescheduling"] and pending["clarification"]
    assert pending["booking"]["time"] == booked["booking"]["time"]
    moved = send(session, "message", 4, "कल सुबह 11 बजे").json()
    assert moved["booking_changed"] and moved["booking"]["time"].endswith("11:00 IST")
    assert moved["details"]["preferred_time"].endswith("11:00 IST")
    cancelled = send(session, "cancel", 5).json()
    assert cancelled["booking_changed"] and cancelled["booking_status"] == "cancelled"
    assert cancelled["booking"] is None


def test_hindi_rag_abstention_urgent_handoff_and_optout(session):
    hindi = send(session, "message", 0, HINDI).json()
    assert hindi["extracted"]["lang"] == "hi"
    assert hindi["extracted"]["preferred_time"] == "tomorrow 10:00"
    faq = send(session, "message", 1, "सेवा समय क्या है?").json()
    assert faq["answer"] and faq["evidence_ids"] == ["faq-6"]
    unknown = send(session, "message", 2, "How much does a toaster repair cost?").json()
    assert unknown["abstained"] and not unknown["evidence_ids"]
    urgent = send(session, "message", 3, "My geyser smells like it's burning.").json()
    assert urgent["handoff"] and urgent["reply"] and not urgent["booking_changed"]
    assert send(session, "message", 4, "Do not call me again.").json()["opt_out"]
    suppressed = send(session, "confirm", 5).json()
    assert suppressed["opt_out"] and suppressed["activity"] == [] and not suppressed["booking_changed"]


def test_manual_alternative_times_require_one_definite_reply(session):
    ambiguous = send(
        session, "message", 0, "My refrigerator is not cooling near Durgapur Market. Tomorrow at 10 AM or 11 AM.",
    ).json()
    assert ambiguous["clarification"] and ambiguous["proposal"] is None
    assert not ambiguous["booking_changed"]
    resolved = send(session, "message", 1, "Tomorrow at 11 AM.").json()
    assert resolved["proposal"]["time"].endswith("11:00 IST")


def test_reported_roman_hindi_and_24_hour_follow_up(session):
    initial = send(session, "message", 0, ROMAN_HINDI).json()
    follow_up = send(session, "message", 1, "tomorrow 10:00").json()
    assert follow_up["clarification"] is None and follow_up["proposal"]["status"] == "available"
    assert initial["proposal"]["time"].endswith("10:00 IST")
    assert follow_up["details"]["appliance_problem"] == "refrigerator not cooling"
    assert follow_up["details"]["address_landmark"] == "near Durgapur Market"
    assert not follow_up["booking_changed"]
    assert send(session, "confirm", 2).json()["booking_changed"]


def test_preferred_time_only_reply_keeps_other_fields(session):
    first = send(session, "message", 0, ROMAN_HINDI.split(" Kal")[0]).json()
    assert first["clarification"] == "Could you please share: preferred time?"
    next_turn = send(session, "message", 1, "tomorrow 10:00").json()
    assert next_turn["proposal"]["status"] == "available"
    assert next_turn["clarification"] is None
    assert next_turn["details"]["appliance_problem"] == first["details"]["appliance_problem"]
    assert next_turn["details"]["address_landmark"] == first["details"]["address_landmark"]


def test_dtmf_three_accepts_named_date_ist(session):
    send(session, "message", 0, REQUEST)
    old = send(session, "confirm", 1).json()
    assert send(session, "reschedule", 2).json()["rescheduling"]
    target = reviewer.datetime.now(reviewer.KOLKATA).date().replace(day=30, month=12)
    if target <= reviewer.datetime.now(reviewer.KOLKATA).date():
        target = target.replace(year=target.year + 1)
    moved = send(session, "message", 3, "30 Dec at 13:00 IST").json()
    assert moved["booking_changed"] and not moved["rescheduling"]
    assert moved["booking"]["time"] == f"{target.strftime('%d %b')}, 13:00 IST"
    assert moved["booking"]["time"] != old["booking"]["time"]


def test_occupied_reschedule_keeps_old_booking_and_accepts_another_time(session):
    send(session, "message", 0, REQUEST)
    old = send(session, "confirm", 1).json()["booking"]
    send(session, "reschedule", 2)
    occupied = send(session, "message", 3, "tomorrow at noon").json()
    assert occupied["decision_reason"] == "requested slot already booked"
    assert occupied["booking"] == old and not occupied["booking_changed"]
    assert occupied["rescheduling"]
    moved = send(session, "message", 4, "tomorrow at 1 PM").json()
    assert moved["booking_changed"] and moved["booking"]["time"].endswith("13:00 IST")


def test_reviewer_keeps_stated_day_across_clarification_and_rejects_invalid_clock(session):
    request = "My refrigerator is not cooling near Durgapur Market. Tomorrow"
    assert send(session, "message", 0, request).json()["clarification"]
    for revision, invalid in enumerate(("06:00", "10:75", "10:00 or 11:00"), start=1):
        result = send(session, "message", revision, invalid).json()
        assert result["clarification"] and result["proposal"] is None
        assert not result["booking_changed"]
    accepted = send(session, "message", 4, "10:00").json()
    assert accepted["proposal"]["time"].endswith("10:00 IST")
    assert accepted["details"]["appliance_problem"] == "refrigerator not cooling"


def test_occupied_proposal_cannot_be_confirmed(session):
    request = REQUEST.replace("10 AM", "noon")
    preview = send(session, "message", 0, request).json()
    assert preview["proposal"]["status"] == "confirmed"
    assert "already booked" in preview["reply"]
    assert not preview["booking_changed"]
    blocked = send(session, "confirm", 1).json()
    assert blocked["handoff"] and not blocked["booking_changed"] and blocked["booking"] is None


def test_garbled_voice_input_does_not_move_a_visit(session):
    noise = send(session, "message", 0, "zz krr sss", source="voice").json()
    assert noise["clarification"] and not noise["proposal"] and not noise["booking_changed"]
    send(session, "message", 1, HINDI, source="voice")
    original = send(session, "confirm", 2).json()["booking"]
    assert send(session, "reschedule", 3).json()["rescheduling"]
    garbled = send(session, "message", 4, "tomorrow 11:00 krr zzzz", source="voice").json()
    assert garbled["clarification"] and garbled["booking"] == original and not garbled["booking_changed"]
    revised = send(session, "message", 5, "कल सुबह 11 बजे", source="voice").json()
    assert revised["booking_changed"] and revised["booking"]["time"].endswith("11:00 IST")


def test_reviewed_voice_urgent_handoff_and_invalid_key_payload(session):
    urgent = send(session, "message", 0, "krr my geyser smells like it's burning", source="voice").json()
    assert urgent["handoff"] and not urgent["booking_changed"]
    assert "burning" in urgent["handoff_reason"].lower()
    assert send(session, "confirm", 1, source="voice").status_code == 422


def test_replay_isolation_and_reset(session):
    second = client.post("/demo/sessions").json()["id"]
    try:
        send(session, "message", 0, REQUEST)
        request_id = str(uuid4())
        first = send(session, "confirm", 1, request_id=request_id)
        assert first.json()["booking_changed"]
        assert send(session, "confirm", 1, request_id=request_id).json() == first.json()
        assert send(session, "cancel", 1, request_id=request_id).status_code == 409
        assert send(session, "confirm", 1).status_code == 409
        assert send(second, "message", 0, REQUEST).json()["proposal"]["status"] == "available"
        assert client.delete(f"/demo/sessions/{session}").status_code == 204
        assert send(session, "confirm", 2).status_code == 404
    finally:
        client.delete(f"/demo/sessions/{second}")


def test_inflight_duplicate_and_error_retire_session(session, monkeypatch):
    entered, release = Event(), Event()
    real = reviewer._execute

    def wait_then_execute(*args):
        entered.set()
        assert release.wait(4)
        return real(*args)

    monkeypatch.setattr(reviewer, "_execute", wait_then_execute)
    with ThreadPoolExecutor() as pool:
        running = pool.submit(send, session, "message", 0, REQUEST)
        try:
            assert entered.wait(4)
            assert send(session, "message", 0, REQUEST).status_code == 409
        finally:
            release.set()
        assert running.result().status_code == 200

    def fail(*args):
        raise RuntimeError("private diagnostic")

    monkeypatch.setattr(reviewer, "_execute", fail)
    error = send(session, "confirm", 1)
    assert error.status_code == 503 and "private diagnostic" not in error.text
    assert send(session, "confirm", 1).status_code == 404
