"""Verify the application on an isolated synthetic dataset in configured stores."""

from __future__ import annotations

import argparse
import os
import re
from contextlib import closing
from datetime import timedelta
from time import sleep
from uuid import UUID, uuid4

from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith import Client, agent_address, tracing_context
from langsmith.address import AgentAddress
from langsmith.utils import LangSmithNotFoundError
from psycopg2 import sql

from app.workflow.graph import ShramiiGraph
from db.isolated import isolated_schema
from db.mongo import get_mongo
from db.postgres import get_connection
from db.seed import build_fixture_records


def _seed(conn) -> None:
    with conn, conn.cursor() as cur:
        for table, rows in build_fixture_records().items():
            for row in rows:
                statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(map(sql.Identifier, row)),
                    sql.SQL(", ").join(sql.Placeholder() for _ in row),
                )
                cur.execute(statement, list(row.values()))
            if rows and "id" in rows[0]:
                cur.execute(
                    sql.SQL("SELECT setval(pg_get_serial_sequence(%s, 'id'), max(id)) FROM {}").format(
                        sql.Identifier(table)
                    ),
                    (table,),
                )


def _read_indexed_run(client: Client, run_id: UUID):
    """Retry read-back only while a newly submitted run is being indexed."""
    for delay in (1, 2, 4, 8):
        try:
            return client.read_run(run_id)
        except LangSmithNotFoundError:
            sleep(delay)
    return client.read_run(run_id)


def _run_cases(
    conn, tracer: Client | None, address: AgentAddress | None, session_id: UUID | None,
) -> int:
    mongo = get_mongo()
    assert type(mongo["decisions"]).__module__.startswith("pymongo.")
    with conn.cursor() as cur:
        cur.execute(
            """SELECT technician_id, count(*) FROM visits
               WHERE status = 'confirmed'
                 AND (scheduled_at AT TIME ZONE 'Asia/Kolkata')::date
                     = (now() AT TIME ZONE 'Asia/Kolkata')::date + 1
               GROUP BY technician_id ORDER BY technician_id"""
        )
        schedule = cur.fetchall()
        cur.execute("SELECT count(*) FROM technicians")
        technicians = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM waitlist")
        waiting = cur.fetchone()[0]
    assert sum(count for _, count in schedule) == 10 and technicians == 3 and waiting == 4
    print(f"Neon TLS={conn.info.ssl_in_use}, tomorrow counts by technician={schedule}, waitlist={waiting}")

    booked = build_fixture_records()["visits"][0]
    base = {
        "customer_id": str(booked["customer_id"]),
        "technician_id": str(booked["technician_id"]),
        "scheduled_at": booked["scheduled_at"] + timedelta(minutes=5),
        "channel": "call",
        "call_response": {"dtmf": "1", "raw_input": "1"},
    }
    graph = ShramiiGraph()
    confirmed_traces = 0
    for name, message, handoff in (
        ("booking", "My refrigerator is not cooling near Durgapur Market. Tomorrow 9 AM.", False),
        ("urgent-handoff", "My geyser smells like it is burning.", True),
        ("ambiguous-handoff", "Help please.", True),
    ):
        run_id = uuid4()
        session = f"synthetic-{name}-{run_id.hex}"
        state = {**base, "session_id": session, "raw_message": message}
        if handoff:
            state["scheduled_at"] += timedelta(minutes=5)
        trace_this_case = tracer is not None and name != "ambiguous-handoff"
        with tracing_context(enabled=trace_this_case, client=tracer, address=address):
            result = graph.run(state, config={"run_id": run_id, "run_name": name})
        assert result["handoff"] is handoff
        assert bool(result.get("_booking_mutated")) is not handoff
        assert not result.get("mongo_persistence_error"), result.get("mongo_persistence_error")
        decision = mongo["decisions"].find_one({"session_id": session, "handoff": handoff})
        transcript = mongo["transcripts"].find_one({"session_id": session})
        assert decision and transcript and transcript["message"] == message
        assert str(decision["_id"]) == result["mongo_document_ids"]["decisions"]
        if handoff:
            assert result["_handoff_persisted"] and decision["handoff_reason"]
        else:
            extracted = mongo["extracted_json"].find_one({"session_id": session})
            assert extracted and extracted["extraction"] == result["extracted"]
            assert result["decision"]["slot_status"] == "confirmed"
        with conn.cursor() as cur:
            cur.execute(
                """SELECT count(*) FROM booking_requests b JOIN visits v
                   ON v.id = (b.result->>'slot_id')::integer
                   WHERE b.request_key = %s AND b.result->>'ok' = 'true' AND v.status='confirmed'""",
                (f"sched-{session}",),
            )
            assert cur.fetchone()[0] == int(not handoff)
        print(f"{name}: SQL and Atlas verified, handoff={handoff}, session={session}, docs={result['mongo_document_ids']}")
        if trace_this_case:
            wait_for_all_tracers()
            tracer.flush()
            try:
                saved = _read_indexed_run(tracer, run_id)
                assert saved.id == run_id and saved.name == name and saved.session_id == session_id
                assert saved.parent_run_id is None and saved.end_time is not None
                print(f"LangSmith verified {name} run {saved.id}: {tracer.get_run_url(run=saved)}")
                confirmed_traces += 1
            except Exception as exc:
                print(f"LangSmith verification stopped for run {run_id} ({_error_status(exc)})")
                tracer = None

    for query, expected in (
        ("सेवा समय क्या है?", ["faq-6"]),
        ("What does fridge not cooling cost?", ["price-1"]),
        ("What is the meaning of life?", []),
    ):
        rag = graph.run({
            "channel": "text", "session_id": f"synthetic-rag-{uuid4().hex}", "rag_query": query,
        })
        assert rag["evidence_ids"] == expected and rag["abstained"] is (not expected)
        assert not rag.get("mongo_persistence_error")
    print("Live graph: pgvector FAQ, price and abstention verified")

    original_at = booked["scheduled_at"]
    target_at = original_at + timedelta(minutes=45)
    request = {
        **base, "session_id": f"synthetic-reschedule-{uuid4().hex}", "scheduled_at": original_at,
        "call_response": {"dtmf": "3", "raw_input": "3", "visit_id": booked["id"]},
        "raw_message": target_at.strftime("Please move it to %Y-%m-%d at %H:%M."),
    }
    moved = graph.run(request)
    again = graph.run(request)
    assert moved["_booking_mutated"] and not moved["handoff"]
    assert again["visit_id"] == moved["visit_id"] and not again["_booking_mutated"]
    with conn.cursor() as cur:
        cur.execute("SELECT status FROM visits WHERE id = %s", (booked["id"],))
        assert cur.fetchone()[0] == "cancelled"
        cur.execute("SELECT scheduled_at, status FROM visits WHERE id = %s", (moved["visit_id"],))
        assert cur.fetchone() == (target_at, "confirmed")
        cur.execute("SELECT count(*) FROM call_responses WHERE request_key IS NOT NULL AND outcome = 'reschedule'")
        assert cur.fetchone()[0] == 1
    print("Live graph: DTMF 3 moved the owned visit; replay returned the same replacement")

    opt_out = graph.run({
        **base, "channel": "text", "session_id": f"synthetic-optout-{uuid4().hex}",
        "raw_message": "Do not call me again.",
    })
    retry = graph.run({**base, "session_id": f"synthetic-suppressed-{uuid4().hex}"})
    with conn.cursor() as cur:
        cur.execute("SELECT opt_out FROM customers WHERE id = %s", (booked["customer_id"],))
        assert cur.fetchone()[0] is True
    assert opt_out["opt_out"] and retry["opt_out"] and retry["turn"] == 0
    print("Opt-out: PostgreSQL flag read back and subsequent outbound simulation suppressed")
    return confirmed_traces


def _error_status(exc: Exception) -> str:
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    if status is None and exc.__cause__ is not None:
        status = getattr(getattr(exc.__cause__, "response", None), "status_code", None)
    if status is None:
        match = re.search(r"\b([45]\d\d) (?:Client|Server) Error\b", str(exc))
        if match:
            status = int(match.group(1))
    return f"HTTP {status}" if isinstance(status, int) else type(exc).__name__


def _agent_session(client: Client, address: AgentAddress) -> UUID:
    agent = client.agents.retrieve(address["id"])
    if agent.id != address["id"]:
        raise ValueError("agent identity mismatch")
    for environment in agent.environments:
        if environment.environment == address["environment"]:
            return UUID(environment.tracer_session_id)
    raise ValueError("configured agent environment is not visible to this token")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    trace_options = parser.add_mutually_exclusive_group()
    trace_options.add_argument("--trace", action="store_true", help="send up to two redacted traces")
    trace_options.add_argument("--trace-preflight", action="store_true", help="check LangSmith agent environment read access")
    args = parser.parse_args()
    if not args.trace_preflight and (
        os.getenv("APP_ENV") != "demo" or os.getenv("MOCK_MODE", "").lower() != "false"
    ):
        parser.error("set APP_ENV=demo and MOCK_MODE=false")
    os.environ["GOOGLE_LLM_ENABLED"] = "false"
    tracer = None
    address = None
    session_id = None
    if args.trace or args.trace_preflight:
        agent_id = os.getenv("LANGSMITH_AGENT_ID")
        environment = os.getenv("LANGSMITH_AGENT_ENVIRONMENT")
        if not os.getenv("LANGSMITH_API_KEY") or not agent_id or not environment:
            parser.error("set LANGSMITH_API_KEY, LANGSMITH_AGENT_ID and LANGSMITH_AGENT_ENVIRONMENT locally")
        try:
            address = agent_address(agent_id, environment)
            tracer = Client(
                hide_inputs=True, hide_outputs=True,
                workspace_id=os.getenv("LANGSMITH_WORKSPACE_ID") or "",
            )
            session_id = _agent_session(tracer, address)
        except Exception as exc:
            raise SystemExit(f"LangSmith agent environment read failed ({_error_status(exc)})") from None
        print(f"LangSmith agent {address['id']} / {address['environment']} verified, session {session_id}")
        if args.trace_preflight:
            return

    with isolated_schema() as schema, closing(get_connection()) as conn, tracing_context(enabled=False):
        print(f"Disposable PostgreSQL schema: {schema}")
        _seed(conn)
        confirmed_traces = _run_cases(conn, tracer, address, session_id)
    if args.trace and confirmed_traces != 2:
        raise SystemExit("LangSmith verification incomplete")


if __name__ == "__main__":
    main()
