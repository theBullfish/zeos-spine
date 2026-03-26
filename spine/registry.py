"""In-memory service registry with expiry."""

import asyncio
import logging
import time

from .models import ServiceEntry

log = logging.getLogger("spine")


class Registry:
    def __init__(self):
        self._services: dict[str, ServiceEntry] = {}
        self._lock = asyncio.Lock()

    async def register(self, entry: ServiceEntry) -> ServiceEntry:
        async with self._lock:
            now = time.time()
            entry.registered_at = now
            entry.last_heartbeat = now
            self._services[entry.service_id] = entry
            log.info("registered: %s (%s) at %s", entry.service_id, entry.kind, entry.base_url)
            return entry

    async def deregister(self, service_id: str) -> None:
        async with self._lock:
            if service_id not in self._services:
                raise KeyError(service_id)
            del self._services[service_id]
            log.info("deregistered: %s", service_id)

    async def heartbeat(self, service_id: str) -> ServiceEntry:
        async with self._lock:
            if service_id not in self._services:
                raise KeyError(service_id)
            self._services[service_id].last_heartbeat = time.time()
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
                log.warning("expired: %s (no heartbeat for %.0fs)", sid, max_age)
            return len(expired)

    @property
    def count(self) -> int:
        return len(self._services)
