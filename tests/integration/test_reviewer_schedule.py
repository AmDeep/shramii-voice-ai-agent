from datetime import date, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from app.api.main import app

client = TestClient(app)

def test_calendar_lifecycle_and_isolation():
    session = client.post("/demo/sessions").json()["id"]
    other = client.post("/demo/sessions").json()["id"]
    try:
        path = f"/demo/sessions/{session}/schedule"
        def schedule(**params):
            response = client.get(path, params=params)
            assert response.status_code == 200, response.text
            return response.json()
        def turn(kind, revision, text=""):
            return client.post(f"/demo/sessions/{session}/turns", json={
                "kind":kind,"revision":revision,"text":text,"request_id":str(uuid4())})
        first = schedule()
        assert first["timezone"] == "Asia/Kolkata"
        assert first["start"] == first["tomorrow"]
        assert len(first["rows"]) == 10
        assert not any(row["owned"] for row in first["rows"])
        assert len(schedule(days=7)["dates"]) == 7
        assert schedule(start=first["today"])["rows"] == []
        assert all(row["technician_id"]=="tech-1" for row in schedule(technician="tech-1")["rows"])
        assert turn("message",0,"My refrigerator is not cooling near Durgapur Market. Tomorrow at 10 AM.").status_code == 200
        assert turn("confirm",1).json()["booking_changed"]
        booked = schedule()
        own = [row for row in booked["rows"] if row["owned"]]
        assert len(own)==1 and own[0]["status"]=="confirmed"
        assert own[0]["scheduled_at"].endswith("+05:30")
        assert not {"customer_id","reason","idempotency_key"} & set(own[0])
        assert not any(row["owned"] for row in client.get(f"/demo/sessions/{other}/schedule").json()["rows"])
        assert turn("confirm",2).status_code==409
        assert schedule()==booked
        assert turn("reschedule",2).status_code==200
        assert turn("message",3,"Tomorrow at 11 AM.").json()["booking_changed"]
        own = [row for row in schedule()["rows"] if row["owned"]]
        assert {(row["status"],row["scheduled_at"][11:16]) for row in own} == {("cancelled","10:00"),("confirmed","11:00")}
        assert turn("cancel",4).json()["booking_changed"]
        assert not any(row["owned"] and row["status"]=="confirmed" for row in schedule()["rows"])
        assert client.get(path,params={"days":2}).status_code==422
        assert client.get(path,params={"technician":"unknown"}).status_code==422
        assert client.get(path,params={"start":"9999-12-31"}).status_code==422
    finally:
        client.delete(f"/demo/sessions/{session}")
        client.delete(f"/demo/sessions/{other}")
    assert client.get(path).status_code==404

def test_calendar_refuses_live_mode(monkeypatch):
    sid=client.post("/demo/sessions").json()["id"]
    try:
        with monkeypatch.context() as m:
            m.setenv("APP_ENV","demo")
            m.setenv("MOCK_MODE","false")
            assert client.get(f"/demo/sessions/{sid}/schedule").status_code==503
    finally:
        client.delete(f"/demo/sessions/{sid}")
