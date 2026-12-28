"""Apply the Shramii schema and knowledge corpus to an explicitly named schema."""

import argparse
from contextlib import closing

from app.services.retrieval import seed_knowledge
from db.postgres import ensure_schema, get_connection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True, help="existing dedicated Shramii schema")
    args = parser.parse_args()
    if args.schema in {"public", "information_schema"} or args.schema.startswith("pg_"):
        parser.error("choose a dedicated application schema")
    with closing(get_connection(schema=args.schema)) as conn:
        ensure_schema(conn)
        seed_knowledge(conn)
    print("Shramii schema and knowledge corpus provisioned")


if __name__ == "__main__":
    main()
