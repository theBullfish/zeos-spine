"""HTTP-level tests: confirm the public API shapes are unchanged.

conftest.py sets SPINE_DB=:memory: before the app is imported, so the app's
module-level registry uses an isolated in-memory store.
"""

from fastapi.testclient import TestClient

from spine.main import app

client = TestClient(app)


def test_register_lookup_heartbeat_deregister_flow():
    entry = {
        "service_id": "svc-1",
        "kind": "worker",
        "base_url": "http://svc-1:8000",
        "capabilities": ["gemm"],
    }

    r = client.post("/register", json=entry)
    assert r.status_code == 200
    assert r.json() == {"ok": True, "service_id": "svc-1"}

    r = client.get("/registry/svc-1")
    assert r.status_code == 200
    body = r.json()
    assert body["service_id"] == "svc-1"
    assert body["kind"] == "worker"
    assert body["capabilities"] == ["gemm"]

    r = client.get("/registry")
    assert r.status_code == 200
    assert any(s["service_id"] == "svc-1" for s in r.json())

    r = client.post("/heartbeat/svc-1")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "service_id": "svc-1"}

    r = client.delete("/deregister/svc-1")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "service_id": "svc-1"}

    r = client.get("/registry/svc-1")
    assert r.status_code == 404


def test_lookup_missing_is_404():
    assert client.get("/registry/does-not-exist").status_code == 404


def test_heartbeat_missing_is_404():
    assert client.post("/heartbeat/does-not-exist").status_code == 404


def test_deregister_missing_is_404():
    assert client.delete("/deregister/does-not-exist").status_code == 404


def test_health_and_index():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["service"] == "Zeos Spine"
