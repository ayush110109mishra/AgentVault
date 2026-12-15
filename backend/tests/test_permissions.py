from typing import Any

from fastapi.testclient import TestClient


def test_unauthenticated_request_to_protected_endpoint_returns_401(
    client: TestClient,
) -> None:
    """Unauthenticated POST /api/v1/workspaces must return 401 Unauthorized."""
    resp = client.post("/api/v1/workspaces", json={"name": "Unauthorized WS"})
    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"


def test_user_cannot_approve_workflow_without_workspace_access(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """User B (Workspace B) must not be able to approve a workflow in Workspace A."""
    tenant_a, tenant_b = two_users_and_workspaces

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Sensitive Workspace A workflow",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": True,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]

    approve_resp = client.post(
        f"/api/v1/workflows/{workflow_id}/approvals",
        json={"decision": "approved", "reason": "Cross-workspace approval attempt"},
        headers=tenant_b["headers"],
    )
    assert approve_resp.status_code in (403, 404), (
        f"Expected 403 or 404 when User B approves Workspace A workflow, "
        f"got {approve_resp.status_code}: {approve_resp.text}"
    )
