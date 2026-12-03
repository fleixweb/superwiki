from __future__ import annotations

from fastapi.testclient import TestClient

from superwiki_core.main import app


def test_admin_and_agent_endpoints_require_auth() -> None:
    client = TestClient(app)

    resp_admin = client.get("/api/v1/admin/fields")
    assert resp_admin.status_code == 401
    body_admin = resp_admin.json()
    assert body_admin["code"] == "AUTH_REQUIRED"
    assert "request_id" in body_admin

    resp_agent = client.get("/api/v1/agent/products/00000000-0000-0000-0000-000000000001")
    assert resp_agent.status_code == 401
    body_agent = resp_agent.json()
    assert body_agent["code"] == "AUTH_REQUIRED"
    assert "request_id" in body_agent
