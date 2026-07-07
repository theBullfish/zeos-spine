"""Service registry with durable SQLite persistence.

The registry keeps an in-memory dict as a fast cache, but a SQLite store is the
source of truth. State is loaded from the store on construction and every
mutation (register / deregister / heartbeat / expire) is written through to the
store, so the registry survives process restarts.

The store location is taken from the ``SPINE_DB`` environment variable and
defaults to ``spine.db`` in the working directory. Pass ``":memory:"`` (or set
``SPINE_DB=:memory:``) for an ephemeral, isolated store — used by the tests.
"""

import asyncio
import logging
import os
import sqlite3
import time

from .models import ServiceEntry

log = logging.getLogger("spine")

DEFAULT_DB = "spine.db"


def _default_db_path() -> str:
    return os.environ.get("SPINE_DB", DEFAULT_DB)


class Registry:
    def __init__(self, db_path: str | None = None):
        self._services: dict[str, ServiceEntry] = {}
        self._lock = asyncio.Lock()
        self.db_path = db_path if db_path is not None else _default_db_path()
        # check_same_thread=False: the async endpoints may run on threads other
        # than the one that created the connection. Access is still serialized
        # by self._lock (and sqlite's own locking), so this is safe.
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._init_db()
        self._load()

    def _init_db(self) -> None:
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS services (
                service_id TEXT PRIMARY KEY,
                data       TEXT NOT NULL
            )
            """
        )
        self._db.commit()

    def _load(self) -> None:
        """Populate the in-memory cache from the store. Called on startup."""
        rows = self._db.execute("SELECT service_id, data FROM services").fetchall()
        for row in rows:
            try:
                entry = ServiceEntry.model_validate_json(row["data"])
                self._services[entry.service_id] = entry
            except Exception:  # pragma: no cover - defensive against bad rows
                log.warning("skipping corrupt registry row: %s", row["service_id"])
        if self._services:
            log.info("loaded %d service(s) from %s", len(self._services), self.db_path)

    def _persist(self, entry: ServiceEntry) -> None:
        self._db.execute(
            "INSERT INTO services (service_id, data) VALUES (?, ?) "
            "ON CONFLICT(service_id) DO UPDATE SET data = excluded.data",
            (entry.service_id, entry.model_dump_json()),
        )
        self._db.commit()

    def _delete(self, service_id: str) -> None:
        self._db.execute("DELETE FROM services WHERE service_id = ?", (service_id,))
        self._db.commit()

    def close(self) -> None:
        """Close the underlying DB connection. Useful for tests/shutdown."""
        self._db.close()

    async def register(self, entry: ServiceEntry) -> ServiceEntry:
        async with self._lock:
            now = time.time()
            entry.registered_at = now
            entry.last_heartbeat = now
            self._services[entry.service_id] = entry
            self._persist(entry)
            log.info("registered: %s (%s) at %s", entry.service_id, entry.kind, entry.base_url)
            return entry

    async def deregister(self, service_id: str) -> None:
        async with self._lock:
            if service_id not in self._services:
                raise KeyError(service_id)
            del self._services[service_id]
            self._delete(service_id)
            log.info("deregistered: %s", service_id)

    async def heartbeat(self, service_id: str) -> ServiceEntry:
        async with self._lock:
            if service_id not in self._services:
                raise KeyError(service_id)
            self._services[service_id].last_heartbeat = time.time()
            self._persist(self._services[service_id])
            return self._services[service_id]

    async def get(self, service_id: str) -> ServiceEntry | None:
        async with self._lock:
            return self._services.get(service_id)

    async def list_all(self) -> list[ServiceEntry]:
        async with self._lock:
            return list(self._services.values())

    async def expire(self, max_age: float = 90.0) -> int:
        async with self._lock:
            now = time.time()
            expired = [
                sid for sid, entry in self._services.items()
                if (now - entry.last_heartbeat) > max_age
            ]
            for sid in expired:
                del self._services[sid]
                self._delete(sid)
                log.warning("expired: %s (no heartbeat for %.0fs)", sid, max_age)
            return len(expired)

    @property
    def count(self) -> int:
        return len(self._services)
