from typing import Any

from fastapi.testclient import TestClient


def test_approve_workflow_transitions_status_to_approved(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Creating an approval-gated workflow and approving it transitions status to 'approved'."""
    tenant_a, _ = two_users_and_workspaces
    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Workflow to approve",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": True,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]
    assert wf_resp.json()["status"] == "awaiting_approval"

    app_resp = client.post(
        f"/api/v1/workflows/{workflow_id}/approvals",
        json={"decision": "approved", "reason": "Looks good"},
        headers=tenant_a["headers"],
    )
    assert app_resp.status_code == 201, app_resp.text
    assert app_resp.json()["decision"] == "approved"

    fetched = client.get(f"/api/v1/workflows/{workflow_id}", headers=tenant_a["headers"])
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["status"] == "approved"


def test_reject_workflow_transitions_status_and_blocks_run_creation(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Rejecting a workflow transitions status to 'rejected' and blocks creating runs for it."""
    tenant_a, _ = two_users_and_workspaces
    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Workflow to reject",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": True,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]

    rej_resp = client.post(
        f"/api/v1/workflows/{workflow_id}/approvals",
        json={"decision": "rejected", "reason": "Too risky"},
        headers=tenant_a["headers"],
    )
    assert rej_resp.status_code == 201, rej_resp.text
    assert rej_resp.json()["decision"] == "rejected"

    fetched = client.get(f"/api/v1/workflows/{workflow_id}", headers=tenant_a["headers"])
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["status"] == "rejected"

    run_resp = client.post(
        f"/api/v1/workflows/{workflow_id}/runs",
        headers=tenant_a["headers"],
    )
    assert run_resp.status_code == 400, (
        f"Expected 400 when creating run for rejected workflow, "
        f"got {run_resp.status_code}: {run_resp.text}"
    )
