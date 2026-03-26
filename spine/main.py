"""Zeos Service Registry — the spine."""

import asyncio
import logging
import os
import time

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routes import router, registry, set_start_time

logging.basicConfig(level=logging.INFO, format="%(asctime)s [spine] %(message)s")
log = logging.getLogger("spine")

PORT = int(os.environ.get("SPINE_PORT", "8500"))


async def _expiry_loop():
    """Background task: expire stale services every 30 seconds."""
    while True:
        await asyncio.sleep(30)
        expired = await registry.expire(max_age=90.0)
        if expired:
            log.info("expired %d stale service(s)", expired)


@asynccontextmanager
async def lifespan(app: FastAPI):
    set_start_time(time.time())
    log.info("Zeos Spine ready on port %d", PORT)
    task = asyncio.create_task(_expiry_loop())
    yield
    task.cancel()
    log.info("Zeos Spine shutting down")


app = FastAPI(title="Zeos Service Registry", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


def run():
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    run()
