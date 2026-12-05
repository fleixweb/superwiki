from fastapi.testclient import TestClient

from superwiki_core.main import app


def test_healthz() -> None:
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_readyz_checks_database_connection() -> None:
    from types import SimpleNamespace

    from superwiki_core import __version__
    from superwiki_core.infrastructure.db.session import get_db_session

    async def execute(_statement: object) -> None:
        return None

    app.dependency_overrides[get_db_session] = lambda: SimpleNamespace(execute=execute)
    try:
        response = TestClient(app).get("/readyz")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ready", "db": "connected", "service": "superwiki-core",
            "version": __version__,
        }
    finally:
        app.dependency_overrides.pop(get_db_session, None)


def test_readyz_does_not_report_connected_when_database_fails() -> None:
    from types import SimpleNamespace

    from superwiki_core.infrastructure.db.session import get_db_session

    async def execute(_statement: object) -> None:
        raise ConnectionError("test database is offline")

    app.dependency_overrides[get_db_session] = lambda: SimpleNamespace(execute=execute)
    try:
        response = TestClient(app).get("/readyz")
        assert response.status_code == 503
        assert response.json()["status"] == "not_ready"
        assert response.json()["db"] == "unreachable"
    finally:
        app.dependency_overrides.pop(get_db_session, None)
