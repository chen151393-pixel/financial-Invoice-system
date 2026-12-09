from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import MagicMock

from backend.core.health import HealthCheck, create_router
from backend.core.middleware import RequestGuard
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError


def engine_with_result():
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value.execute.return_value.scalar_one.return_value = 1
    return engine


def test_liveness_does_not_claim_database_readiness():
    engine = engine_with_result()
    health = HealthCheck(engine)
    app = FastAPI()
    app.add_middleware(RequestGuard, secure=False)
    app.include_router(create_router(health))
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        response = client.get("/api/health/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "not_ready"}
        assert response.headers["cache-control"] == "no-store"
        engine.connect.assert_not_called()

        health.start()
        response = client.get("/api/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
        assert response.headers["cache-control"] == "no-store"
        health.stop()
        assert client.get("/api/health/ready").status_code == 503


def test_failed_database_probe_is_private_and_recovers(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("backend.core.health.monotonic", lambda: clock[0])
    engine = engine_with_result()
    engine.connect.side_effect = OperationalError("private SQL", {}, Exception("secret@db-host"))
    health = HealthCheck(engine)
    health.start()
    app = FastAPI()
    app.include_router(create_router(health))
    with TestClient(app) as client:
        response = client.get("/api/health/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "not_ready"}
        assert health.ready() is False
        assert engine.connect.call_count == 1
        engine.connect.side_effect = None
        clock[0] += 1.01
        assert health.ready() is True
        assert health.ready() is True
        assert engine.connect.call_count == 2
        clock[0] += 5.01
        assert health.ready() is True
        assert engine.connect.call_count == 3


def test_slow_probe_does_not_queue_more_database_checks():
    entered, release = Event(), Event()
    engine = engine_with_result()

    def connect():
        entered.set()
        assert release.wait(5)
        return engine.connect.return_value

    engine.connect.side_effect = connect
    health = HealthCheck(engine)
    health.start()
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(health.ready)
        try:
            assert entered.wait(5)
            assert all(health.ready() is False for _ in range(30))
            assert engine.connect.call_count == 1
            # 关闭期间，即使在途检查成功也不能重新报告就绪。
            health.stop()
        finally:
            release.set()
        assert pending.result(timeout=5) is False


def test_missing_engine_is_not_ready():
    health = HealthCheck(None)
    health.start()
    assert health.ready() is False
