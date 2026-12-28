"""Pure PyMongo database layer with optional JSON-persisted local fallback.

In production, set MONGODB_URI to connect straight to MongoDB (replica set or
standalone mongod). Locally, when MONGODB_URI is unset, GazeLead wraps
mongomock behind a thread-safe JSON-persisted proxy using bson.json_util so all
pure PyMongo queries, indexes, and updates work identically with zero daemon
setup. When GAZELEAD_TEST_MODE=1, an isolated in-memory store is used.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from bson import json_util
from django.conf import settings
import mongomock
import pymongo

_LOCK = threading.RLock()
_DB_INSTANCE: Any = None
_RAW_CLIENT: Any = None

COLLECTION_NAMES = (
    "gazelead_team",
    "gazelead_leads",
    "gazelead_blueprints",
    "gazelead_playbooks",
    "gazelead_dispatch_quotas",
    "gazelead_audit_logs",
    "gazelead_integrations",
    "gazelead_outbox",
)


class PersistedCollectionProxy:
    """Forwards standard PyMongo collection methods and persists writes to JSON."""

    def __init__(self, collection: Any, parent: "PersistedDatabaseProxy") -> None:
        self._col = collection
        self._parent = parent

    def __getattr__(self, name: str) -> Any:
        return getattr(self._col, name)

    def insert_one(self, *args: Any, **kwargs: Any) -> Any:
        with _LOCK:
            res = self._col.insert_one(*args, **kwargs)
            self._parent._persist()
            return res

    def insert_many(self, *args: Any, **kwargs: Any) -> Any:
        with _LOCK:
            res = self._col.insert_many(*args, **kwargs)
            self._parent._persist()
            return res

    def update_one(self, *args: Any, **kwargs: Any) -> Any:
        with _LOCK:
            res = self._col.update_one(*args, **kwargs)
            self._parent._persist()
            return res

    def update_many(self, *args: Any, **kwargs: Any) -> Any:
        with _LOCK:
            res = self._col.update_many(*args, **kwargs)
            self._parent._persist()
            return res

    def replace_one(self, *args: Any, **kwargs: Any) -> Any:
        with _LOCK:
            res = self._col.replace_one(*args, **kwargs)
            self._parent._persist()
            return res

    def find_one_and_update(self, *args: Any, **kwargs: Any) -> Any:
        with _LOCK:
            res = self._col.find_one_and_update(*args, **kwargs)
            self._parent._persist()
            return res

    def delete_one(self, *args: Any, **kwargs: Any) -> Any:
        with _LOCK:
            res = self._col.delete_one(*args, **kwargs)
            self._parent._persist()
            return res

    def delete_many(self, *args: Any, **kwargs: Any) -> Any:
        with _LOCK:
            res = self._col.delete_many(*args, **kwargs)
            self._parent._persist()
            return res


class PersistedDatabaseProxy:
    """Thread-safe JSON-backed mongomock database matching PyMongo's interface."""

    backend_mode = "local_mongomock_persisted"

    def __init__(self, raw_db: Any, store_path: Path | None) -> None:
        self._db = raw_db
        self._store_path = store_path
        if store_path is not None:
            self._load()

    def _load(self) -> None:
        if not self._store_path or not self._store_path.exists():
            return
        try:
            raw_text = self._store_path.read_text(encoding="utf-8")
            if not raw_text.strip():
                return
            payload = json_util.loads(raw_text)
            if not isinstance(payload, dict):
                return
            for col_name, docs in payload.items():
                if isinstance(docs, list) and docs:
                    col = self._db[col_name]
                    col.delete_many({})
                    col.insert_many(docs)
        except Exception:
            # Start fresh if local snapshot file is corrupt.
            pass

    def _persist(self) -> None:
        if self._store_path is None:
            return
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                name: list(self._db[name].find({})) for name in COLLECTION_NAMES
            }
            tmp_path = self._store_path.with_suffix(".tmp")
            tmp_path.write_text(json_util.dumps(data, indent=2), encoding="utf-8")
            os.replace(tmp_path, self._store_path)
        except Exception:
            pass

    def __getitem__(self, name: str) -> PersistedCollectionProxy:
        return PersistedCollectionProxy(self._db[name], self)

    def __getattr__(self, name: str) -> Any:
        if name in COLLECTION_NAMES:
            return PersistedCollectionProxy(self._db[name], self)
        return getattr(self._db, name)

    def list_collection_names(self) -> list[str]:
        return list(self._db.list_collection_names())


def ensure_indexes(db: Any) -> None:
    """Create all unique, sparse, and compound indexes idempotently."""
    db["gazelead_team"].create_index([("user_id", pymongo.ASCENDING)], unique=True)

    db["gazelead_leads"].create_index(
        [("company_domain", pymongo.ASCENDING)], unique=True
    )
    db["gazelead_leads"].create_index(
        [("linkedin_url", pymongo.ASCENDING)], sparse=True
    )
    db["gazelead_leads"].create_index(
        [("assigned_to_id", pymongo.ASCENDING), ("status", pymongo.ASCENDING)]
    )

    db["gazelead_blueprints"].create_index(
        [("slug", pymongo.ASCENDING)], unique=True
    )
    db["gazelead_blueprints"].create_index([("lead_id", pymongo.ASCENDING)])
    db["gazelead_blueprints"].create_index([("is_published", pymongo.ASCENDING)])

    db["gazelead_playbooks"].create_index(
        [("slug", pymongo.ASCENDING)], unique=True
    )
    db["gazelead_playbooks"].create_index(
        [
            ("geography", pymongo.ASCENDING),
            ("industry", pymongo.ASCENDING),
            ("pillar", pymongo.ASCENDING),
        ]
    )

    db["gazelead_dispatch_quotas"].create_index(
        [("rep_id", pymongo.ASCENDING), ("date_ist", pymongo.ASCENDING)], unique=True
    )

    db["gazelead_audit_logs"].create_index([("timestamp", pymongo.DESCENDING)])
    db["gazelead_audit_logs"].create_index([("lead_id", pymongo.ASCENDING)])
    db["gazelead_audit_logs"].create_index(
        [("actor_id", pymongo.ASCENDING), ("action", pymongo.ASCENDING)]
    )

    db["gazelead_integrations"].create_index(
        [("provider_key", pymongo.ASCENDING)], unique=True
    )

    db["gazelead_outbox"].create_index([("created_at", pymongo.DESCENDING)])


def get_db() -> Any:
    """Return the singleton pure PyMongo database (or local persisted fallback)."""
    global _DB_INSTANCE, _RAW_CLIENT
    with _LOCK:
        if _DB_INSTANCE is not None:
            return _DB_INSTANCE

        db_name = getattr(settings, "MONGODB_DB_NAME", "syncgaze_gazelead")
        mongo_uri = getattr(settings, "MONGODB_URI", "")
        test_mode = getattr(settings, "GAZELEAD_TEST_MODE", False)

        if mongo_uri and not test_mode:
            client = pymongo.MongoClient(
                mongo_uri,
                maxPoolSize=20,
                serverSelectionTimeoutMS=5000,
            )
            db = client[db_name]
            setattr(db, "backend_mode", "mongodb")
            _RAW_CLIENT = client
            _DB_INSTANCE = db
        else:
            client = mongomock.MongoClient()
            raw_db = client[db_name]
            store_path = (
                None
                if test_mode
                else Path(getattr(settings, "GAZELEAD_STORE_PATH"))
            )
            db = PersistedDatabaseProxy(raw_db, store_path)
            if test_mode:
                db.backend_mode = "test_mongomock_memory"
            _RAW_CLIENT = client
            _DB_INSTANCE = db

        ensure_indexes(_DB_INSTANCE)
        return _DB_INSTANCE


def reset_test_db() -> Any:
    """Reset the database to a clean in-memory mongomock instance for unit tests."""
    global _DB_INSTANCE, _RAW_CLIENT
    with _LOCK:
        db_name = getattr(settings, "MONGODB_DB_NAME", "syncgaze_gazelead")
        _RAW_CLIENT = mongomock.MongoClient()
        proxy = PersistedDatabaseProxy(_RAW_CLIENT[db_name], None)
        proxy.backend_mode = "test_mongomock_memory"
        _DB_INSTANCE = proxy
        ensure_indexes(_DB_INSTANCE)
        return _DB_INSTANCE


def get_backend_label(db: Any) -> str:
    mode = getattr(db, "backend_mode", "mongodb")
    if mode == "mongodb":
        return "MongoDB Live"
    if mode == "test_mongomock_memory":
        return "In-Memory Test Store"
    return "Local Persisted Store"
