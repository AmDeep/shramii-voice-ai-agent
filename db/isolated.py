"""Provision disposable PostgreSQL schemas for the hosted verification gates."""

import os
from contextlib import closing, contextmanager
from uuid import uuid4

from psycopg2 import sql

from app.services.retrieval import seed_knowledge
from db.postgres import ensure_schema, get_connection


@contextmanager
def isolated_schema():
    schema = f"shramii_verify_{uuid4().hex}"
    old = os.environ.get("SHRAMII_POSTGRES_SCHEMA")
    ident = sql.Identifier(schema)
    with closing(get_connection(schema="pg_catalog")) as admin:
        if "-pooler." in admin.info.host:
            raise RuntimeError("isolated verification requires a direct connection")
        with admin, admin.cursor() as cur:
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(ident))
        try:
            with closing(get_connection(schema=schema)) as conn:
                ensure_schema(conn)
                seed_knowledge(conn)
            os.environ["SHRAMII_POSTGRES_SCHEMA"] = schema
            yield schema
        finally:
            if old is None:
                os.environ.pop("SHRAMII_POSTGRES_SCHEMA", None)
            else:
                os.environ["SHRAMII_POSTGRES_SCHEMA"] = old
            with admin, admin.cursor() as cur:
                cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(ident))
