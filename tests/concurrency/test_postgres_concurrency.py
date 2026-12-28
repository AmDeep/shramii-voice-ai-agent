"""PostgreSQL concurrency integration test (Phase B).

Two simultaneous requests for the same technician/time via independent
PostgreSQL connections; exactly one booking succeeds (partial unique index
visits_no_overlap_active enforces this at the DB layer).

Also covers: hold expiry (DB-time), idempotency (safe retries),
cancellation + waitlist promotion, ownership validation before cancel.

Skips gracefully when PostgreSQL is unavailable (offline/CI without DB).
"""

from __future__ import annotations

import os
import threading
from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

try:
    from psycopg2.errors import CheckViolation
    from psycopg2.extras import RealDictCursor
    _HAS_PSYCOPG2 = True
except ImportError:
    _HAS_PSYCOPG2 = False

from app.services.retrieval import answer_query
from db.isolated import isolated_schema as provision_isolated_schema
from db.postgres import (
    cancel_slot_postgres,
    claim_slot_postgres,
    confirm_slot_postgres,
    reschedule_slot_postgres,
)
from db.postgres import (
    get_connection as connect_postgres,
)

KOLKATA = ZoneInfo("Asia/Kolkata")

TECH_ID = 1
CUST_1 = 1
CUST_2 = 2
WAITLIST_CUST = 3
LOC_ID = 1
SKILL_ID = 1
SLOT_TIME = (datetime.now(KOLKATA) + timedelta(days=1)).replace(
    hour=10, minute=0, second=0, microsecond=0
).isoformat()


@pytest.fixture(scope="module")
def isolated_schema():
    if os.getenv("SHRAMII_TEST_POSTGRES") != "true":
        pytest.skip("set SHRAMII_TEST_POSTGRES=true to test the configured PostgreSQL")
    if not _HAS_PSYCOPG2:
        pytest.fail("psycopg2 unavailable")

    with provision_isolated_schema() as schema:
        def connect():
            return connect_postgres(schema=schema)

        yield connect


def _seed_basic_data(conn):
    """Insert minimal locations, skills, technicians, customers for the test."""
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO locations (name, area, timezone) VALUES (%s,%s,%s) ON CONFLICT (name) DO NOTHING RETURNING id",
            ("Durgapur", "Paschim Bardhaman", "Asia/Kolkata"),
        )
        row = cur.fetchone()
        loc_id = row[0] if row else LOC_ID

        cur.execute(
            "INSERT INTO skills (name) VALUES (%s) ON CONFLICT (name) DO NOTHING RETURNING id",
            ("refrigerator",),
        )
        row = cur.fetchone()
        skill_id = row[0] if row else SKILL_ID

        # technicians.name has no UNIQUE constraint -> SELECT-then-INSERT
        # (same pattern as db/setup_pg.py; ON CONFLICT (name) would error)
        cur.execute("SELECT id FROM technicians WHERE name = %s", ("Tech One",))
        row = cur.fetchone()
        tech_id = row[0] if row else None
        if tech_id is None:
            cur.execute(
                "INSERT INTO technicians (name, location_id, active) VALUES (%s,%s,%s) RETURNING id",
                ("Tech One", loc_id, True),
            )
            tech_id = cur.fetchone()[0]

        cur.execute(
            "INSERT INTO technician_skills (technician_id, skill_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (tech_id, skill_id),
        )

        for cid, name, phone in [
            (CUST_1, "Customer One", "synthetic-1"),
            (CUST_2, "Customer Two", "synthetic-2"),
            (WAITLIST_CUST, "Waitlist Customer", "synthetic-3"),
        ]:
            cur.execute(
                "INSERT INTO customers (id, name, phone_syn, address_landmark, opt_out) VALUES (%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING",
                (cid, name, phone, "near Durgapur Market", False),
            )

        # visits.id / waitlist.id are SERIAL; the seed inserted explicit ids,
        # so realign both sequences to MAX(id) + 1 before claim/waitlist inserts.
            cur.execute(
                "SELECT setval(pg_get_serial_sequence('visits', 'id'), "
                "COALESCE((SELECT MAX(id) FROM visits), 1), true)"
            )
            cur.execute(
                "SELECT setval(pg_get_serial_sequence('waitlist', 'id'), "
                "COALESCE((SELECT MAX(id) FROM waitlist), 1), true)"
            )

        conn.commit()
    return tech_id, loc_id, skill_id


def _cleanup_visits(conn):
    """Remove test visits so the test is repeatable."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM visits WHERE technician_id = %s AND scheduled_at = %s", (TECH_ID, SLOT_TIME))
        cur.execute("DELETE FROM waitlist WHERE customer_id = %s", (WAITLIST_CUST,))
        conn.commit()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_postgres_available_skips_gracefully(isolated_schema):
    """If PostgreSQL is unavailable, this test reports skip (not failure)."""
    conn = isolated_schema()
    conn.close()


def test_concurrent_claims_exactly_one_winner(isolated_schema):
    """Two independent DB connections claim same tech/time; exactly one wins."""
    conn = isolated_schema()

    try:
        _seed_basic_data(conn)
        _cleanup_visits(conn)

        results = []
        lock = threading.Lock()

        def claim(customer_id: str, key: str):
            c = isolated_schema()
            try:
                result = claim_slot_postgres(
                    c,
                    technician_id=TECH_ID,
                    scheduled_at=SLOT_TIME,
                    customer_id=int(customer_id),
                    idempotency_key=key,
                    hold_minutes=60,
                    reason="concurrent claim test",
                )
                with lock:
                    results.append(result)
            finally:
                c.close()

        t1 = threading.Thread(target=claim, args=(CUST_1, "key-pg-conc-1"))
        t2 = threading.Thread(target=claim, args=(CUST_2, "key-pg-conc-2"))

        t1.start()
        t2.start()
        t1.join()
        t2.join()

        successes = [r for r in results if r.get("ok")]
        failures = [r for r in results if not r.get("ok")]
        assert len(successes) == 1, f"Expected exactly 1 success, got {len(successes)}: {results}"
        assert len(failures) == 1, f"Expected exactly 1 failure, got {len(failures)}: {results}"
        assert successes[0]["status"] in ("held", "confirmed")
        assert failures[0]["reason"] and "already booked" in failures[0]["reason"].lower()

        # Verify DB state: exactly one active visit
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, status, customer_id FROM visits
                WHERE technician_id = %s AND scheduled_at = %s
                """,
                (TECH_ID, SLOT_TIME),
            )
            rows = cur.fetchall()
        active = [r for r in rows if r["status"] in ("held", "confirmed")]
        assert len(active) == 1, f"Expected exactly 1 active visit in DB, got {len(active)}: {rows}"

    finally:
        _cleanup_visits(conn)
        conn.close()


def test_idempotent_retry_same_key(isolated_schema):
    """Same idempotency key on two connections returns the same result."""
    conn = isolated_schema()

    try:
        _seed_basic_data(conn)
        _cleanup_visits(conn)

        key = "key-pg-idem-1"
        r1 = claim_slot_postgres(
            conn, TECH_ID, SLOT_TIME, CUST_1, key, hold_minutes=60, reason="idem test"
        )
        assert r1.get("ok") is True, f"First claim should succeed: {r1}"

        # Same key again -> idempotent repeat, no duplicate row
        r2 = claim_slot_postgres(
            conn, TECH_ID, SLOT_TIME, CUST_1, key, hold_minutes=60, reason="idem test"
        )
        assert r2.get("ok") is True, f"Repeat claim should succeed (idempotent): {r2}"
        assert r2 == {**r1, "replayed": True}
        assert r1.get("slot_id") == r2.get("slot_id"), "Same slot id for idempotent repeat"
        wrong_customer = claim_slot_postgres(conn, TECH_ID, SLOT_TIME, CUST_2, key)
        assert wrong_customer["ok"] is False
        assert wrong_customer["reason"] == "idempotency key already used"

        # Different key for same slot -> rejected (double booking)
        r3 = claim_slot_postgres(
            conn, TECH_ID, SLOT_TIME, CUST_2, "key-pg-idem-2", hold_minutes=60, reason="idem test"
        )
        assert r3.get("ok") is False, f"Different key for booked slot should fail: {r3}"

        # Verify exactly one row
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT count(*) AS n FROM visits WHERE technician_id = %s AND scheduled_at = %s",
                (TECH_ID, SLOT_TIME),
            )
            count = cur.fetchone()["n"]
        assert count == 1, f"Expected exactly 1 visit row, got {count}"

    finally:
        _cleanup_visits(conn)
        conn.close()


def test_hold_expiry_db_time(isolated_schema):
    """A held slot past its DB-time TTL cannot be confirmed (stale confirmation)."""
    conn = isolated_schema()

    try:
        _seed_basic_data(conn)
        _cleanup_visits(conn)

        # Claim with hold_minutes=1 (held, expires in 1 minute)
        r = claim_slot_postgres(
            conn, TECH_ID, SLOT_TIME, CUST_1, "key-pg-hold-1", hold_minutes=1, reason="hold test"
        )
        assert r.get("ok") is True, f"Hold claim should succeed: {r}"
        assert r.get("status") == "held", f"Expected held status: {r}"

        # Manually expire the hold by updating hold_expires_at to the past
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE visits SET hold_expires_at = now() - interval '1 minute' WHERE id = %s",
                (r["slot_id"],),
            )
            conn.commit()

        # Confirm should fail: hold expired
        r2 = confirm_slot_postgres(
            conn, TECH_ID, SLOT_TIME, "key-pg-hold-confirm-1", customer_id=CUST_1, hold_visit_id=r["slot_id"]
        )
        assert r2.get("ok") is False, f"Expired hold confirm should fail: {r2}"
        assert "expired" in (r2.get("reason") or "").lower(), f"Reason should mention expiry: {r2}"

        # Slot should now be available again
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT status FROM visits WHERE id = %s",
                (r["slot_id"],),
            )
            row = cur.fetchone()
        assert row["status"] == "available", f"Slot should be available after hold expiry: {row}"
        replacement = claim_slot_postgres(
            conn, TECH_ID, SLOT_TIME, CUST_1, "key-pg-hold-replacement", hold_minutes=5,
        )
        assert replacement["ok"] and replacement["slot_id"] != r["slot_id"]
        stale = confirm_slot_postgres(
            conn, TECH_ID, SLOT_TIME, "key-pg-hold-stale", CUST_1, r["slot_id"],
        )
        assert stale["ok"] is False and stale["reason"] == "hold identity does not match"
        assert confirm_slot_postgres(
            conn, TECH_ID, SLOT_TIME, "key-pg-hold-replacement-confirm", CUST_1, replacement["slot_id"],
        )["status"] == "confirmed"

    finally:
        _cleanup_visits(conn)
        conn.close()


def test_cancel_and_waitlist_promotion(isolated_schema):
    """Cancel releases slot; waitlist promotion returns next eligible customer."""
    conn = isolated_schema()

    try:
        _seed_basic_data(conn)
        _cleanup_visits(conn)

        # Claim a slot
        r = claim_slot_postgres(
            conn, TECH_ID, SLOT_TIME, CUST_1, "key-pg-wl-1", hold_minutes=None, reason="wl test"
        )
        assert r.get("ok") is True, f"Claim should succeed: {r}"

        # Add waitlist entry for a different customer. Clear any
        # pre-existing entries for this location/skill (seed data or
        # prior runs) first so promotion is deterministic and returns
        # the row this test inserts.
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM waitlist WHERE location_id = %s AND skill_id = %s",
                (LOC_ID, SKILL_ID),
            )
            cur.execute(
                """
                INSERT INTO waitlist (customer_id, location_id, skill_id, eligible)
                VALUES (%s, %s, %s, TRUE)
                RETURNING id
                """,
                (WAITLIST_CUST, LOC_ID, SKILL_ID),
            )
            conn.commit()

        # Cancel and consume the waitlist entry in one transaction.
        r2 = cancel_slot_postgres(
            conn, TECH_ID, SLOT_TIME, "key-pg-wl-cancel-1",
            customer_id=CUST_1, skill_id=SKILL_ID,
        )
        assert r2.get("ok") is True, f"Cancel should succeed: {r2}"
        assert r2.get("status") == "cancelled", f"Expected cancelled: {r2}"

        # Verify slot is cancelled
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT status FROM visits WHERE id = %s",
                (r["slot_id"],),
            )
            row = cur.fetchone()
        assert row["status"] == "cancelled", f"Slot should be cancelled: {row}"

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT status, customer_id FROM visits WHERE id = %s", (r2["refill_visit_id"],))
            assert cur.fetchone() == {"status": "confirmed", "customer_id": WAITLIST_CUST}
            cur.execute("SELECT eligible FROM waitlist WHERE customer_id = %s", (WAITLIST_CUST,))
            assert cur.fetchone()["eligible"] is False

        retry = cancel_slot_postgres(
            conn, TECH_ID, SLOT_TIME, "key-pg-wl-cancel-1",
            customer_id=CUST_1, skill_id=SKILL_ID,
        )
        assert retry["refill_visit_id"] == r2["refill_visit_id"]

    finally:
        _cleanup_visits(conn)
        conn.close()


def test_ownership_rejects_cancel_by_other_customer(isolated_schema):
    """A customer cannot cancel another customer's active booking."""
    conn = isolated_schema()

    try:
        _seed_basic_data(conn)
        _cleanup_visits(conn)

        # Customer 1 books the slot
        r = claim_slot_postgres(
            conn, TECH_ID, SLOT_TIME, CUST_1, "key-pg-own-1", hold_minutes=None, reason="ownership test"
        )
        assert r.get("ok") is True, f"Claim should succeed: {r}"

        rejected = cancel_slot_postgres(
            conn, TECH_ID, SLOT_TIME, "other-customer-cancel", customer_id=CUST_2
        )
        assert rejected["ok"] is False and rejected["reason"] == "ownership mismatch"
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT customer_id, status FROM visits WHERE id = %s",
                (r["slot_id"],),
            )
            row = cur.fetchone()
        assert row["customer_id"] == CUST_1, f"Slot owned by cust-1: {row}"
        assert row["status"] in ("confirmed", "held"), f"Slot should be active: {row}"

    finally:
        _cleanup_visits(conn)
        conn.close()


def test_pgvector_uses_stored_evidence_and_abstains_on_missing_source(isolated_schema):
    with closing(isolated_schema()) as conn:
        for query, expected in (
            ("आपका service समय क्या है?", ["faq-6"]),
            ("फ्रिज ठंडा नहीं कर रहा, कितना खर्च होगा?", ["price-1"]),
            ("फ्रिज compressor बदलने की कीमत क्या है?", []),
            ("जीवन का अर्थ क्या है?", []),
        ):
            result = answer_query("vector-test", query, conn=conn)
            assert result.evidence_ids == expected
            assert result.abstained is (not expected)
        with conn.cursor() as cur:
            cur.execute("DELETE FROM rag_documents WHERE source_id = 'faq-6'")
        assert answer_query("vector-test", "service hours", conn=conn).abstained
        conn.rollback()
        assert answer_query("vector-test", "service hours", conn=conn).evidence_ids == ["faq-6"]


def test_reschedule_rejects_conflict_and_replays_after_lifecycle_changes(isolated_schema):
    with closing(isolated_schema()) as conn:
        _seed_basic_data(conn)
        source = datetime.fromisoformat(SLOT_TIME) + timedelta(minutes=5)
        target = source + timedelta(minutes=5)
        blocked = target + timedelta(minutes=5)
        held = claim_slot_postgres(conn, TECH_ID, source, CUST_1, "move-hold", hold_minutes=5)
        assert held["ok"]
        confirmed = confirm_slot_postgres(
            conn, TECH_ID, source, "move-confirm", CUST_1, held["slot_id"],
        )
        assert confirmed["ok"]
        assert claim_slot_postgres(conn, TECH_ID, blocked, CUST_2, "move-block")["ok"]
        rejected = reschedule_slot_postgres(
            conn, TECH_ID, source, blocked, CUST_1, held["slot_id"], "move-conflict",
        )
        assert not rejected["ok"] and "already booked" in rejected["reason"]
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM visits WHERE id = %s", (held["slot_id"],))
            assert cur.fetchone()[0] == "confirmed"
        args = (TECH_ID, source, target, CUST_1, held["slot_id"], "move-success")
        moved = reschedule_slot_postgres(conn, *args)
        assert moved["ok"] and moved["slot_id"] != held["slot_id"]
        assert moved["previous_visit_id"] == held["slot_id"]
        cancelled = cancel_slot_postgres(
            conn, TECH_ID, target, "move-cancel", customer_id=CUST_1, visit_id=moved["slot_id"],
        )
        assert cancelled["ok"]
        assert claim_slot_postgres(
            conn, TECH_ID, source, CUST_1, "move-hold", hold_minutes=5,
        ) == {**held, "replayed": True}
        assert confirm_slot_postgres(
            conn, TECH_ID, source, "move-confirm", CUST_1, held["slot_id"],
        ) == {**confirmed, "replayed": True}
        assert reschedule_slot_postgres(conn, *args) == {**moved, "replayed": True}
        assert not cancel_slot_postgres(
            conn, TECH_ID, target, "move-success", customer_id=CUST_1, visit_id=moved["slot_id"],
        )["ok"]
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM visits WHERE id IN (%s, %s)", (held["slot_id"], moved["slot_id"]))
            assert cur.fetchall() == [("cancelled",), ("cancelled",)]


def test_simultaneous_same_key_replays_single_outcome(isolated_schema):
    from concurrent.futures import ThreadPoolExecutor

    target = datetime.fromisoformat(SLOT_TIME) + timedelta(minutes=20)
    barrier = threading.Barrier(2, timeout=10)

    def claim():
        with closing(isolated_schema()) as conn:
            barrier.wait()
            return claim_slot_postgres(conn, TECH_ID, target, CUST_1, "same-key-race")

    with closing(isolated_schema()) as conn:
        _seed_basic_data(conn)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(claim) for _ in range(2)]
        first, second = sorted((future.result() for future in futures), key=lambda result: result["replayed"])
    assert first["ok"] and not first["replayed"]
    assert second == {**first, "replayed": True}


def test_reschedule_rolls_back_visit_and_request_on_database_error(isolated_schema):
    with closing(isolated_schema()) as conn:
        _seed_basic_data(conn)
        old_at = datetime.fromisoformat(SLOT_TIME) + timedelta(minutes=30)
        new_at = old_at + timedelta(minutes=5)
        old = claim_slot_postgres(conn, TECH_ID, old_at, CUST_1, "rollback-source")
        with conn, conn.cursor() as cur:
            cur.execute(
                """ALTER TABLE visits ADD CONSTRAINT verify_rollback
                   CHECK (reason IS DISTINCT FROM 'rescheduled' OR status <> 'cancelled') NOT VALID"""
            )
        args = (TECH_ID, old_at, new_at, CUST_1, old["slot_id"], "rollback-move")
        try:
            with pytest.raises(CheckViolation):
                reschedule_slot_postgres(conn, *args)
            with conn.cursor() as cur:
                cur.execute("SELECT status FROM visits WHERE id = %s", (old["slot_id"],))
                assert cur.fetchone()[0] == "confirmed"
                cur.execute("SELECT count(*) FROM visits WHERE technician_id = %s AND scheduled_at = %s", (TECH_ID, new_at))
                assert cur.fetchone()[0] == 0
                cur.execute("SELECT count(*) FROM booking_requests WHERE request_key = 'rollback-move'")
                assert cur.fetchone()[0] == 0
        finally:
            with conn, conn.cursor() as cur:
                cur.execute("ALTER TABLE visits DROP CONSTRAINT verify_rollback")
        assert reschedule_slot_postgres(conn, *args)["ok"]
