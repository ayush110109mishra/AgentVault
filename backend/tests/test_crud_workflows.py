from typing import Any

from fastapi.testclient import TestClient


def test_create_workflow_with_requires_approval_true_starts_awaiting_approval(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Workflow with requires_approval=True starts in status 'awaiting_approval'."""
    tenant_a, _ = two_users_and_workspaces
    resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Approval-gated workflow",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": True,
        },
        headers=tenant_a["headers"],
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["status"] == "awaiting_approval"
    assert created["requires_approval"] is True

    fetched = client.get(
        f"/api/v1/workflows/{created['id']}",
        headers=tenant_a["headers"],
    )
    assert fetched.status_code == 200, fetched.text
    assert fetched.json() == created


def test_create_workflow_with_requires_approval_false_starts_pending(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Workflow with requires_approval=False starts in status 'pending' and persists identically."""
    tenant_a, _ = two_users_and_workspaces
    resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Direct workflow",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["status"] == "pending"
    assert created["requires_approval"] is False

    fetched = client.get(
        f"/api/v1/workflows/{created['id']}",
        headers=tenant_a["headers"],
    )
    assert fetched.status_code == 200, fetched.text
    assert fetched.json() == created


def test_get_nonexistent_workflow_returns_404(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Fetching a nonexistent workflow ID returns 404."""
    tenant_a, _ = two_users_and_workspaces
    resp = client.get("/api/v1/workflows/999999", headers=tenant_a["headers"])
    assert resp.status_code == 404, resp.text
