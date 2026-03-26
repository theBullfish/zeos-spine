"""Spine API routes."""

from fastapi import APIRouter, HTTPException

from .models import ServiceEntry
from .registry import Registry

router = APIRouter()
registry = Registry()


@router.get("/")
async def index():
    return {
        "service": "Zeos Spine",
        "version": "0.1.0",
        "services": registry.count,
    }


@router.get("/registry")
async def list_services() -> list[ServiceEntry]:
    return await registry.list_all()


@router.get("/registry/{service_id}")
async def get_service(service_id: str) -> ServiceEntry:
    entry = await registry.get(service_id)
    if entry is None:
        raise HTTPException(404, f"service not found: {service_id}")
    return entry


@router.post("/register")
async def register(entry: ServiceEntry):
    registered = await registry.register(entry)
    return {"ok": True, "service_id": registered.service_id}


@router.post("/heartbeat/{service_id}")
async def heartbeat(service_id: str):
    try:
        entry = await registry.heartbeat(service_id)
        return {"ok": True, "service_id": entry.service_id}
    except KeyError:
        raise HTTPException(404, f"service not found: {service_id}")


@router.delete("/deregister/{service_id}")
async def deregister(service_id: str):
    try:
        await registry.deregister(service_id)
        return {"ok": True, "service_id": service_id}
    except KeyError:
        raise HTTPException(404, f"service not found: {service_id}")


@router.get("/health")
async def health():
    import time
    return {
        "status": "ok",
        "services": registry.count,
        "uptime_seconds": time.time() - _start_time,
    }


_start_time = 0.0


def set_start_time(t: float):
    global _start_time
    _start_time = t
