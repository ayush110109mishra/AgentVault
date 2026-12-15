from typing import Any

from fastapi.testclient import TestClient


def test_workflow_in_workspace_a_not_retrievable_by_user_b(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """A workflow created in Workspace A must not be retrievable by User B (Workspace B)."""
    tenant_a, tenant_b = two_users_and_workspaces

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Confidential Workspace A workflow",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]

    get_resp = client.get(
        f"/api/v1/workflows/{workflow_id}",
        headers=tenant_b["headers"],
    )
    assert get_resp.status_code in (403, 404), (
        f"Expected 403 or 404 when User B retrieves Workspace A workflow, "
        f"got {get_resp.status_code}: {get_resp.text}"
    )
