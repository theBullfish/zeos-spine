"""Registry unit tests: CRUD, persistence, restart-survival, isolation."""

import asyncio

from spine.models import ServiceEntry
from spine.registry import Registry


def _entry(sid="alpha", **kw):
    defaults = dict(kind="worker", base_url="http://alpha:9000", capabilities=["gemm"])
    defaults.update(kw)
    return ServiceEntry(service_id=sid, **defaults)


def test_register_and_lookup():
    async def body():
        reg = Registry(db_path=":memory:")
        await reg.register(_entry("alpha"))
        got = await reg.get("alpha")
        assert got is not None
        assert got.service_id == "alpha"
        assert got.kind == "worker"
        assert got.capabilities == ["gemm"]
        # register stamps timestamps
        assert got.registered_at > 0
        assert got.last_heartbeat > 0
        assert reg.count == 1
        reg.close()

    asyncio.run(body())


def test_list_all():
    async def body():
        reg = Registry(db_path=":memory:")
        await reg.register(_entry("a"))
        await reg.register(_entry("b"))
        ids = {e.service_id for e in await reg.list_all()}
        assert ids == {"a", "b"}
        reg.close()

    asyncio.run(body())


def test_deregister():
    async def body():
        reg = Registry(db_path=":memory:")
        await reg.register(_entry("alpha"))
        await reg.deregister("alpha")
        assert await reg.get("alpha") is None
        assert reg.count == 0
        # deregistering an unknown id raises KeyError
        try:
            await reg.deregister("nope")
            assert False, "expected KeyError"
        except KeyError:
            pass
        reg.close()

    asyncio.run(body())


def test_update_via_reregister():
    async def body():
        reg = Registry(db_path=":memory:")
        await reg.register(_entry("alpha", base_url="http://old:1"))
        await reg.register(_entry("alpha", base_url="http://new:2"))
        got = await reg.get("alpha")
        assert got.base_url == "http://new:2"
        assert reg.count == 1  # upsert, not duplicate
        reg.close()

    asyncio.run(body())


def test_heartbeat_updates_timestamp():
    async def body():
        reg = Registry(db_path=":memory:")
        await reg.register(_entry("alpha"))
        before = (await reg.get("alpha")).last_heartbeat
        await asyncio.sleep(0.01)
        updated = await reg.heartbeat("alpha")
        assert updated.last_heartbeat > before
        try:
            await reg.heartbeat("missing")
            assert False, "expected KeyError"
        except KeyError:
            pass
        reg.close()

    asyncio.run(body())


def test_expire_removes_stale_and_persists():
    async def body():
        reg = Registry(db_path=":memory:")
        await reg.register(_entry("stale"))
        # force the entry to look ancient
        (await reg.get("stale")).last_heartbeat = 0.0
        n = await reg.expire(max_age=1.0)
        assert n == 1
        assert await reg.get("stale") is None
        reg.close()

    asyncio.run(body())


def test_restart_survival(tmp_path):
    """THE proof: write state, destroy the Registry object, recreate a new one
    pointing at the same on-disk SQLite file, and confirm the state survived."""
    db_file = str(tmp_path / "spine.db")

    async def phase_write():
        reg = Registry(db_path=db_file)
        await reg.register(_entry("alpha", kind="gemm-node", base_url="http://a:1",
                                  capabilities=["matmul"], metadata={"rack": 7}))
        await reg.register(_entry("beta", kind="router"))
        await reg.deregister("beta")  # deletion must also be durable
        assert reg.count == 1
        reg.close()  # tear down: connection closed, object discarded

    asyncio.run(phase_write())

    async def phase_reload():
        reg2 = Registry(db_path=db_file)  # fresh object loads from disk in __init__
        assert reg2.count == 1
        got = await reg2.get("alpha")
        assert got is not None
        assert got.kind == "gemm-node"
        assert got.base_url == "http://a:1"
        assert got.capabilities == ["matmul"]
        assert got.metadata == {"rack": 7}
        # the deregistered service must NOT come back
        assert await reg2.get("beta") is None
        reg2.close()

    asyncio.run(phase_reload())


def test_memory_stores_are_isolated():
    """Two :memory: registries must not share state (prevents test leakage)."""
    async def body():
        r1 = Registry(db_path=":memory:")
        r2 = Registry(db_path=":memory:")
        await r1.register(_entry("only-in-r1"))
        assert r1.count == 1
        assert r2.count == 0
        assert await r2.get("only-in-r1") is None
        r1.close()
        r2.close()

    asyncio.run(body())
