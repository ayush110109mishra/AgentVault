from typing import Any

from fastapi.testclient import TestClient


def test_extremely_long_workflow_goal_handled_gracefully(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """A 10,000+ character workflow goal succeeds or validates cleanly (never 500)."""
    tenant_a, _ = two_users_and_workspaces
    long_goal = "A" * 12000

    resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": long_goal,
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert resp.status_code in (201, 400, 422), resp.text
    if resp.status_code == 201:
        assert resp.json()["goal"] == long_goal


def test_sql_injection_payload_stored_as_literal_text(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """SQL-injection-style text is stored literally by the ORM without executing SQL."""
    tenant_a, _ = two_users_and_workspaces
    sqli_goal = "'; DROP TABLE users; --"

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": sqli_goal,
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    assert wf_resp.json()["goal"] == sqli_goal

    # Confirm users table is intact by logging in with User A
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": tenant_a["email"], "password": "testpassword123"},
    )
    assert login_resp.status_code == 200, login_resp.text


def test_missing_required_fields_return_422(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Missing required fields on POST endpoints return 422, not 500."""
    tenant_a, _ = two_users_and_workspaces

    r_reg = client.post("/api/v1/auth/register", json={})
    assert r_reg.status_code == 422, r_reg.text

    r_ws = client.post("/api/v1/workspaces", json={}, headers=tenant_a["headers"])
    assert r_ws.status_code == 422, r_ws.text

    r_wf = client.post("/api/v1/workflows", json={}, headers=tenant_a["headers"])
    assert r_wf.status_code == 422, r_wf.text
