"""PostgreSQL integration for Shramii booking transactions (Phase 4).

Wraps the deterministic scheduler (app.services.booking) with real PostgreSQL
transactions so that claim/confirm/cancel are atomic and the partial unique
index prevents overlapping active bookings per technician/time.

Prefers DATABASE_URL (Neon / hosted PostgreSQL) with sslmode=require for TLS.
Falls back to individual POSTGRES_* env vars for local development.

All mutations run inside a transaction; the DB is the canonical source of truth.
If DATABASE_URL is not set or PostgreSQL is unavailable, functions raise
ConnectionError — callers must not silently fall back to untrusted model output.

Environment variables (from .env.example):
    DATABASE_URL        (preferred, e.g. Neon connection string with sslmode=require)
    POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD
    (fallback for local dev)
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

try:
    import psycopg2
    from psycopg2 import sql
    from psycopg2.errors import (
    DuplicateColumn,
    DuplicateObject,
    DuplicateTable,
)
    from psycopg2.extensions import make_dsn, parse_dsn
    from psycopg2.extras import Json, RealDictCursor
    _HAS_PSYCOPG2 = True
except ImportError:  # pragma: no cover — psycopg2-binary is a declared dependency
    psycopg2 = None  # type: ignore[assignment]
    DuplicateColumn = DuplicateObject = DuplicateTable = None  # type: ignore[assignment]
    _HAS_PSYCOPG2 = False

from app.services.booking import (
    VISIT_STATUS_AVAILABLE,
    VISIT_STATUS_CONFIRMED,
    VISIT_STATUS_HELD,
)


def _build_dsn() -> str:
    """Build a libpq connection string from env vars.

    Prefers DATABASE_URL (Neon / hosted PostgreSQL) with sslmode=require
    for TLS. Falls back to individual POSTGRES_* env vars for local dev.
    """
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        # Neon requires TLS; enforce sslmode=require unless already present
        if "sslmode=" not in database_url:
            separator = "&" if "?" in database_url else "?"
            database_url += f"{separator}sslmode=require"
        return database_url

    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    dbname = os.getenv("POSTGRES_DB", "shramii")
    user = os.getenv("POSTGRES_USER", "shramii")
    password = os.getenv("POSTGRES_PASSWORD", "")

    parts = [
        f"host={host}",
        f"port={port}",
        f"dbname={dbname}",
        f"user={user}",
    ]
    if password:
        parts.append(f"password={password}")
    return " ".join(parts)


def get_connection(*, schema: str | None = None):
    """Open a PostgreSQL connection. Raises ConnectionError if psycopg2
    is not installed or the connection fails."""
    if not _HAS_PSYCOPG2:
        raise ConnectionError(
            "psycopg2-binary is not installed. Install requirements.txt "
            "or run in mock mode (APP_ENV=mock) for offline development."
        )
    schema = schema or os.getenv("SHRAMII_POSTGRES_SCHEMA")
    dsn = _build_dsn()
    if schema:
        endpoint, _, domain = parse_dsn(dsn).get("host", "").partition(".")
        if domain.endswith(".neon.tech") and endpoint.endswith("-pooler"):
            # Neon transaction pooling cannot guarantee a session search_path.
            dsn = make_dsn(dsn, host=f"{endpoint.removesuffix('-pooler')}.{domain}")
    try:
        conn = psycopg2.connect(dsn, connect_timeout=8)
        conn.autocommit = False
        if schema:
            try:
                with conn, conn.cursor() as cur:
                    cur.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
                    cur.execute("SELECT current_schemas(false)")
                    if cur.fetchone()[0] != [schema]:
                        raise ConnectionError("Configured PostgreSQL schema unavailable")
            except Exception:
                conn.close()
                raise
        return conn
    except psycopg2.OperationalError as exc:
        raise ConnectionError("Cannot connect to PostgreSQL") from exc


def _split_sql_statements(schema_sql: str) -> list[str]:
    """Split a DDL script into individual statements.

    Skips blank lines and full-line comments (--). Splits on a trailing
    semicolon; statements are executed one at a time so that one statement
    failing with "already exists" does not abort the rest.
    """
    statements: list[str] = []
    buffer: list[str] = []
    for line in schema_sql.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buffer.append(line)
        if stripped.endswith(";"):
            statements.append("\n".join(buffer))
            buffer = []
    remainder = "\n".join(buffer).strip()
    if remainder:
        statements.append(remainder)
    return statements


def ensure_schema(conn) -> None:
    """Idempotently create the schema from db/schema.sql. Safe to run on
    every startup; re-running on an existing schema is a no-op rather than
    aborting the caller's transaction.

    Each statement runs under autocommit as its own transaction, and
    "already exists" errors (DuplicateTable / DuplicateObject /
    DuplicateColumn) are skipped.
    """
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    previous_autocommit = conn.autocommit
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT n.nspname FROM pg_extension e JOIN pg_namespace n
                   ON n.oid = e.extnamespace WHERE e.extname = 'vector'"""
            )
            extension = cur.fetchone()
            if not extension:
                raise RuntimeError("pgvector must be installed before provisioning")
            prefix = sql.Identifier(extension[0]).as_string(conn)
            schema_sql = re.sub(
                r"\b(vector|vector_cosine_ops)\b",
                lambda match: f"{prefix}.{match.group()}",
                schema_sql,
            )
            for statement in _split_sql_statements(schema_sql):
                try:
                    cur.execute(statement)
                except (DuplicateTable, DuplicateObject, DuplicateColumn):
                    # Idempotent re-run: object already exists -> keep going.
                    continue
    finally:
        conn.autocommit = previous_autocommit
        if not previous_autocommit:
            conn.commit()


# --- atomic booking mutations ------------------------------------------------

def _slot_time(value: str | datetime) -> str:
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("slot time requires an explicit timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def _failure(reason, row=None):
    return {
        "ok": False,
        "slot_id": row["id"] if row else None,
        "status": row["status"] if row else None,
        "reason": reason,
    }


def _success(row, reason, **details):
    return {
        "ok": True, "slot_id": row["id"], "status": row["status"],
        "reason": reason, **details,
    }


def _booking_request(conn, key, operation, arguments, change):
    """Reserve the key, apply the mutation, and commit the result together."""
    if not key or not key.strip():
        raise ValueError("idempotency key is required")
    with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """INSERT INTO booking_requests (request_key, operation, arguments)
               VALUES (%s, %s, %s) ON CONFLICT DO NOTHING RETURNING request_key""",
            (key, operation, Json(arguments)),
        )
        if cur.fetchone() is None:
            cur.execute(
                "SELECT operation, arguments, result FROM booking_requests WHERE request_key = %s",
                (key,),
            )
            prior = cur.fetchone()
            if prior["operation"] != operation or prior["arguments"] != arguments:
                return _failure("idempotency key already used")
            return {**prior["result"], "replayed": True}

        # Older deployments stored only the latest key on each visit. A
        # retained legacy key must never be allowed to perform a new write.
        cur.execute("SELECT 1 FROM visits WHERE idempotency_key = %s", (key,))
        result = (
            _failure("legacy idempotency key already used")
            if cur.fetchone() else change(cur)
        )
        cur.execute(
            "UPDATE booking_requests SET result = %s WHERE request_key = %s",
            (Json(result), key),
        )
        return {**result, "replayed": False}


def _lock_technician(cur, technician_id):
    # Serialize writes for a technician, including requests for empty slots.
    cur.execute("SELECT id FROM technicians WHERE id = %s AND active FOR UPDATE", (technician_id,))
    return cur.fetchone() is not None


def _active_visit(cur, technician_id, scheduled_at):
    cur.execute(
        """SELECT id, status, customer_id, hold_expires_at,
                  COALESCE(hold_expires_at <= clock_timestamp(), status = 'held') AS expired
           FROM visits
           WHERE technician_id = %s AND scheduled_at = %s AND status IN ('held', 'confirmed')
           FOR UPDATE""",
        (technician_id, scheduled_at),
    )
    return cur.fetchone()


def _release_expired(cur, row):
    if row and row["status"] == VISIT_STATUS_HELD and row["expired"]:
        cur.execute(
            """UPDATE visits SET status = 'available', hold_expires_at = NULL,
                                 reason = 'hold expired (database time)', updated_at = now()
               WHERE id = %s""",
            (row["id"],),
        )
        return True
    return False


def _insert_visit(cur, technician_id, scheduled_at, customer_id, status, reason, hold_minutes=None):
    cur.execute(
        """INSERT INTO visits (customer_id, technician_id, scheduled_at, status,
                               hold_expires_at, reason)
           VALUES (%s, %s, %s, %s, clock_timestamp() + %s::integer * interval '1 minute', %s)
           ON CONFLICT (technician_id, scheduled_at) WHERE status IN ('held', 'confirmed')
           DO NOTHING RETURNING id, status""",
        (customer_id, technician_id, scheduled_at, status, hold_minutes, reason),
    )
    return cur.fetchone()


def claim_slot_postgres(
    conn, technician_id: int, scheduled_at: str | datetime, customer_id: int,
    idempotency_key: str, hold_minutes: int | None = None, reason: str | None = None,
) -> dict:
    """Claim a technician slot or create a hold using the database clock."""
    scheduled_at = _slot_time(scheduled_at)
    args = [technician_id, scheduled_at, customer_id, hold_minutes, reason]

    def change(cur):
        if hold_minutes is not None and not 1 <= hold_minutes <= 60:
            return _failure("hold must be between 1 and 60 minutes")
        if not _lock_technician(cur, technician_id):
            return _failure("technician unavailable")
        row = _active_visit(cur, technician_id, scheduled_at)
        if row and not _release_expired(cur, row):
            return _failure("slot already booked for this technician/time", row)
        status = VISIT_STATUS_CONFIRMED if hold_minutes is None else VISIT_STATUS_HELD
        message = reason or ("claimed" if hold_minutes is None else "held")
        created = _insert_visit(cur, technician_id, scheduled_at, customer_id, status, message, hold_minutes)
        return _success(created, message) if created else _failure("slot already booked for this technician/time")

    return _booking_request(conn, idempotency_key, "claim", args, change)


def confirm_slot_postgres(
    conn, technician_id: int, scheduled_at: str | datetime, idempotency_key: str,
    customer_id: int | None = None, hold_visit_id: int | None = None,
) -> dict:
    """Confirm an owned hold using the identity returned by its claim."""
    scheduled_at = _slot_time(scheduled_at)
    args = [technician_id, scheduled_at, customer_id, hold_visit_id]

    def change(cur):
        if not _lock_technician(cur, technician_id):
            return _failure("technician unavailable")
        row = _active_visit(cur, technician_id, scheduled_at)
        if not row:
            return _failure("no slot found for this technician/time")
        if customer_id is None or row["customer_id"] != customer_id:
            return _failure("ownership mismatch")
        if hold_visit_id is None or row["id"] != hold_visit_id:
            return _failure("hold identity does not match")
        if _release_expired(cur, row):
            row["status"] = VISIT_STATUS_AVAILABLE
            return _failure("hold expired before confirmation; stale confirmation rejected", row)
        if row["status"] == VISIT_STATUS_CONFIRMED:
            return _success(row, "already confirmed", mutated=False)
        if row["status"] != VISIT_STATUS_HELD:
            return _failure("slot not in held state", row)
        cur.execute(
            """UPDATE visits SET status = 'confirmed', hold_expires_at = NULL,
                                 reason = 'confirmed', updated_at = now()
               WHERE id = %s RETURNING id, status""",
            (row["id"],),
        )
        return _success(cur.fetchone(), "confirmed")

    return _booking_request(conn, idempotency_key, "confirm", args, change)


def _close_visit(cur, visit_id, reason):
    cur.execute(
        """UPDATE visits SET status = 'cancelled', hold_expires_at = NULL,
                             reason = %s, updated_at = now()
           WHERE id = %s RETURNING id, status""",
        (reason, visit_id),
    )
    return cur.fetchone()


def _refill_slot(cur, technician_id, scheduled_at, customer_id, skill_id):
    if skill_id is None:
        return None
    cur.execute(
        """
        SELECT w.id, w.customer_id
        FROM waitlist w
        JOIN technicians t ON t.location_id = w.location_id
        JOIN technician_skills s ON s.technician_id = t.id AND s.skill_id = w.skill_id
        JOIN customers c ON c.id = w.customer_id
        WHERE t.id = %s AND t.active AND w.skill_id = %s AND w.eligible
          AND NOT c.opt_out AND w.customer_id <> %s
          AND NOT EXISTS (
              SELECT 1 FROM visits v WHERE v.customer_id = w.customer_id
                AND v.scheduled_at = %s AND v.status IN ('held', 'confirmed')
          )
        ORDER BY w.created_at, w.id
        LIMIT 1 FOR UPDATE OF w SKIP LOCKED
        """,
        (technician_id, skill_id, customer_id, scheduled_at),
    )
    candidate = cur.fetchone()
    if not candidate:
        return None
    refill = _insert_visit(
        cur, technician_id, scheduled_at, candidate["customer_id"],
        VISIT_STATUS_CONFIRMED, "waitlist refill",
    )
    if refill:
        cur.execute("UPDATE waitlist SET eligible = FALSE WHERE id = %s", (candidate["id"],))
        return refill["id"]
    return None


def cancel_slot_postgres(
    conn, technician_id: int, scheduled_at: str | datetime, idempotency_key: str,
    *, customer_id: int | None = None, skill_id: int | None = None,
    visit_id: int | None = None,
) -> dict:
    """Cancel an owned booking and optionally refill its slot."""
    scheduled_at = _slot_time(scheduled_at)
    args = [technician_id, scheduled_at, customer_id, skill_id, visit_id]

    def change(cur):
        if not _lock_technician(cur, technician_id):
            return _failure("technician unavailable")
        row = _active_visit(cur, technician_id, scheduled_at)
        if not row:
            return _failure("no slot found for this technician/time")
        if customer_id is None or row["customer_id"] != customer_id:
            return _failure("ownership mismatch")
        if visit_id is not None and row["id"] != visit_id:
            return _failure("visit identity does not match")
        if _release_expired(cur, row):
            return _failure("hold expired before cancellation")
        cancelled = _close_visit(cur, row["id"], "cancelled")
        refill = _refill_slot(cur, technician_id, scheduled_at, customer_id, skill_id)
        reason = "cancelled and refilled from waitlist" if refill else "cancelled"
        return _success(cancelled, reason, refill_visit_id=refill)

    return _booking_request(conn, idempotency_key, "cancel", args, change)


def reschedule_slot_postgres(
    conn, technician_id: int, scheduled_at: str | datetime, new_scheduled_at: str | datetime,
    customer_id: int, visit_id: int, idempotency_key: str, *, skill_id: int | None = None,
) -> dict:
    """Move an owned appointment to another time with the same technician."""
    source = _slot_time(scheduled_at)
    target = _slot_time(new_scheduled_at)
    args = [technician_id, source, target, customer_id, visit_id, skill_id]

    def change(cur):
        local = datetime.fromisoformat(target).astimezone(ZoneInfo("Asia/Kolkata"))
        if not 8 <= local.hour < 20 or target == source:
            return _failure("choose a different time within 08:00–20:00 Asia/Kolkata")
        cur.execute("SELECT %s::timestamptz > clock_timestamp() AS future", (target,))
        if not cur.fetchone()["future"]:
            return _failure("reschedule time must be in the future")
        if not _lock_technician(cur, technician_id):
            return _failure("technician unavailable")
        old = _active_visit(cur, technician_id, source)
        if not old or old["id"] != visit_id or old["customer_id"] != customer_id:
            return _failure("original visit identity or ownership does not match")
        if old["status"] != VISIT_STATUS_CONFIRMED:
            return _failure("reschedule requires a confirmed visit")
        other = _active_visit(cur, technician_id, target)
        if other and not _release_expired(cur, other):
            return _failure("requested slot already booked")
        cur.execute(
            """SELECT 1 FROM visits WHERE customer_id = %s AND scheduled_at = %s
               AND (status = 'confirmed' OR (status = 'held' AND hold_expires_at > clock_timestamp()))""",
            (customer_id, target),
        )
        if cur.fetchone():
            return _failure("customer already has a booking at the requested time")
        new = _insert_visit(cur, technician_id, target, customer_id, VISIT_STATUS_CONFIRMED, "rescheduled")
        if not new:
            return _failure("requested slot already booked")
        _close_visit(cur, old["id"], "rescheduled")
        refill = _refill_slot(cur, technician_id, source, customer_id, skill_id)
        return _success(new, "rescheduled", previous_visit_id=old["id"], refill_visit_id=refill)

    return _booking_request(conn, idempotency_key, "reschedule", args, change)



def record_call_response_postgres(
    conn,
    visit_id: Optional[int],
    dtmf: Optional[str],
    outcome: str,
    raw_input: Optional[str] = None,
    request_key: str | None = None,
) -> dict:
    """Persist a calling-agent DTMF outcome. No booking mutation on invalid/no_answer."""
    visit_id = int(visit_id) if visit_id is not None else None
    with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            INSERT INTO call_responses (visit_id, dtmf, outcome, raw_input, request_key)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (request_key) WHERE request_key IS NOT NULL DO NOTHING
            RETURNING id, recorded_at
            """,
            (visit_id, dtmf, outcome, raw_input, request_key),
        )
        row = cur.fetchone()
        if row is None:
            cur.execute(
                "SELECT id, recorded_at, visit_id, dtmf, outcome, raw_input FROM call_responses WHERE request_key = %s",
                (request_key,),
            )
            row = cur.fetchone()
            if tuple(row[field] for field in ("visit_id", "dtmf", "outcome", "raw_input")) != (
                visit_id, dtmf, outcome, raw_input,
            ):
                raise ValueError("call request key already used")
        return {"response_id": row["id"], "recorded_at": row["recorded_at"].isoformat() if row["recorded_at"] else None}


def promote_waitlist_postgres(
    conn,
    location_id: int,
    skill_id: int,
) -> Optional[dict]:
    """Return the top eligible waitlist entry for a location/skill (for offer after cancellation)."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT id, customer_id, location_id, skill_id, eligible, created_at
            FROM waitlist
            WHERE location_id = %s AND skill_id = %s AND eligible = TRUE
            ORDER BY created_at ASC
            LIMIT 1
            """,
            (location_id, skill_id),
        )
        row = cur.fetchone()
        if not row:
            return None
        return {
            "entry_id": row["id"],
            "customer_id": row["customer_id"],
            "location_id": row["location_id"],
            "skill_id": row["skill_id"],
            "eligible": row["eligible"],
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        }


# --- connection verification -------------------------------------------------

def verify_connection() -> dict:
    """Run a minimal SELECT 1 against PostgreSQL and report pgvector status.

    Returns a dict with keys: connected (bool), pgvector (bool), error (str|None).
    No secret values are ever included in the result.
    """
    result = {"connected": False, "pgvector": False, "error": None}
    try:
        conn = get_connection()
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            row = cur.fetchone()
            result["pgvector"] = row is not None
        result["connected"] = True
        conn.close()
    except Exception as exc:  # noqa: BLE001 — report, do not raise
        result["error"] = type(exc).__name__
    return result


__all__ = [
    "get_connection",
    "ensure_schema",
    "claim_slot_postgres",
    "confirm_slot_postgres",
    "cancel_slot_postgres",
    "reschedule_slot_postgres",
    "record_call_response_postgres",
    "promote_waitlist_postgres",
    "verify_connection",
]
