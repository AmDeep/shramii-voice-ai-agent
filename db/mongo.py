"""MongoDB client for transcripts, extracted JSON, decisions, opt-outs.

Live mode uses pymongo and requires MONGODB_URI. Explicit mock mode uses
an in-memory client and does not connect to Atlas.

Collections:
- transcripts: session transcripts (raw input, extracted fields, outcomes)
- extracted_json: Pydantic-validated extractions with provenance
- decisions: scheduling decisions, handoff reasons, reviewer overrides
- opt_outs: customer opt-out records (E08)

No secret values are printed or logged.
"""

from __future__ import annotations

import os
from datetime import datetime
from functools import lru_cache
from typing import Any, Optional
from zoneinfo import ZoneInfo

from app.config import mock_mode

try:
    from pymongo import MongoClient as _RealMongoClient
    from pymongo.errors import PyMongoError
    _HAS_PYMONGO = True
except ImportError:  # pragma: no cover — pymongo is a declared dependency
    _RealMongoClient = None  # type: ignore[assignment]
    PyMongoError = Exception  # type: ignore[misc, assignment]
    _HAS_PYMONGO = False


# ---------------------------------------------------------------------------
# Phase 3 mock client (kept isolated: used only in offline/mock mode)
# ---------------------------------------------------------------------------

class MockInsertResult:
    def __init__(self, inserted_id: Any):
        self.inserted_id = inserted_id


class MockCollection:
    """Mock pymongo Collection with insert_one, find_one, find, count_documents."""

    def __init__(self, name: str, store: list[dict[str, Any]]):
        self.name = name
        self._store = store

    def insert_one(self, document: dict[str, Any]) -> MockInsertResult:
        doc = dict(document)
        doc.setdefault("_id", str(len(self._store) + 1))
        doc.setdefault("created_at", datetime.now(ZoneInfo("Asia/Kolkata")).isoformat())
        self._store.append(doc)
        return MockInsertResult(inserted_id=doc["_id"])

    def find_one(self, filter: Optional[dict[str, Any]] = None) -> Optional[dict[str, Any]]:
        filter = filter or {}
        for doc in self._store:
            if self._matches(doc, filter):
                return dict(doc)
        return None

    def find(self, filter: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
        filter = filter or {}
        return [dict(doc) for doc in self._store if self._matches(doc, filter)]

    def count_documents(self, filter: Optional[dict[str, Any]] = None) -> int:
        return len(self.find(filter))

    @staticmethod
    def _matches(doc: dict[str, Any], filter: dict[str, Any]) -> bool:
        for key, value in filter.items():
            if key not in doc or doc[key] != value:
                return False
        return True


class MockClient:
    """In-memory mock mirroring the collection-shaped API (offline only)."""

    def __init__(self, uri: Optional[str] = None, db_name: str = "shramii"):
        self.uri = uri
        self.db_name = db_name
        self._connected = True
        self._collections: dict[str, list[dict[str, Any]]] = {
            "transcripts": [],
            "extracted_json": [],
            "decisions": [],
            "opt_outs": [],
        }

    def __getitem__(self, name: str) -> MockCollection:
        return MockCollection(name, self._collections.setdefault(name, []))

    def get_collection(self, name: str) -> MockCollection:
        return self[name]

    def close(self) -> None:
        self._connected = False

    def ping(self) -> bool:
        return self._connected

    def list_collection_names(self) -> list[str]:
        return list(self._collections.keys())


# ---------------------------------------------------------------------------
# Phase 4 client: real pymongo when configured, mock otherwise
# ---------------------------------------------------------------------------

class MongoClient:
    """MongoDB client for Shramii.

    Real mode connects to MONGODB_URI and uses the explicit ``shramii``
    database; collections transcripts / extracted_json / decisions / opt_outs
    are created lazily on first write. The in-memory client is selected only
    when APP_ENV=mock or MOCK_MODE=true.
    """

    def __init__(self, uri: Optional[str] = None, db_name: str = "shramii"):
        self.uri = uri or os.getenv("MONGODB_URI")
        self.db_name = db_name
        self._real: Optional[_RealMongoClient] = None
        self._db: Any = None
        self._mock: Optional[MockClient] = None
        self._connected = False

        if mock_mode():
            self._mock = MockClient(db_name=db_name)
            self._connected = self._mock.ping()
            return
        if not self.uri or not _HAS_PYMONGO:
            raise ConnectionError("MongoDB configuration or pymongo unavailable")

        try:
            self._real = _RealMongoClient(self.uri, serverSelectionTimeoutMS=5000)
            self._real.admin.command("ping")
            self._db = self._real[self.db_name]
            self._connected = True
        except (PyMongoError, OSError, ValueError) as exc:
            if self._real is not None:
                self._real.close()
            raise ConnectionError(f"MongoDB unavailable ({type(exc).__name__})") from None

    # -- collection access ----------------------------------------------------

    def __getitem__(self, name: str) -> Any:
        if self._mock is not None:
            return self._mock[name]
        return self._db[name]  # type: ignore[index]

    def get_collection(self, name: str) -> Any:
        return self[name]

    # -- lifecycle ------------------------------------------------------------

    def close(self) -> None:
        if self._real is not None:
            self._real.close()
        if self._mock is not None:
            self._mock.close()

    def connected(self) -> bool:
        return self._connected

    def ping(self) -> bool:
        if self._mock is not None:
            return self._mock.ping()
        try:
            assert self._real is not None
            self._real.admin.command("ping")
            return True
        except Exception:  # noqa: BLE001
            return False

    def list_collection_names(self) -> list[str]:
        if self._mock is not None:
            return self._mock.list_collection_names()
        return self._db.list_collection_names()  # type: ignore[union-attr]


# Module-level singleton: real pymongo client when MONGODB_URI is configured
# and live mode is chosen; in-memory mock otherwise.
@lru_cache(maxsize=1)
def get_mongo() -> MongoClient:
    """Return the MongoDB client: real pymongo in live mode, in-memory mock
    in offline/mock mode."""
    return MongoClient()


__all__ = [
    "MongoClient",
    "MockClient",
    "MockCollection",
    "MockInsertResult",
    "get_mongo",
]
