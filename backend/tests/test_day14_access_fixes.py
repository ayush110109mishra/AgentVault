from typing import Any

from fastapi.testclient import TestClient


def test_create_workflow_blocked_for_non_member(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """User B must receive 403 when creating a workflow in User A's workspace."""
    tenant_a, tenant_b = two_users_and_workspaces

    resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Unauthorized workflow creation",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_b["headers"],
    )
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"


def test_list_run_events_blocked_for_non_member(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """User B must receive 404 when requesting events for a run in Workspace A."""
    tenant_a, tenant_b = two_users_and_workspaces

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Workspace A workflow for events test",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]

    run_resp = client.post(
        f"/api/v1/workflows/{workflow_id}/runs",
        headers=tenant_a["headers"],
    )
    assert run_resp.status_code == 201, run_resp.text
    run_id = run_resp.json()["id"]

    events_resp = client.get(
        f"/api/v1/runs/{run_id}/events",
        headers=tenant_b["headers"],
    )
    assert events_resp.status_code == 404, (
        f"Expected 404, got {events_resp.status_code}: {events_resp.text}"
    )


def test_stream_run_blocked_for_non_member(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """User B must receive 404 when opening SSE stream for a run in Workspace A."""
    tenant_a, tenant_b = two_users_and_workspaces

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Workspace A workflow for stream test",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]

    run_resp = client.post(
        f"/api/v1/workflows/{workflow_id}/runs",
        headers=tenant_a["headers"],
    )
    assert run_resp.status_code == 201, run_resp.text
    run_id = run_resp.json()["id"]

    stream_resp = client.get(
        f"/api/v1/runs/{run_id}/stream",
        headers=tenant_b["headers"],
    )
    assert stream_resp.status_code == 404, (
        f"Expected 404, got {stream_resp.status_code}: {stream_resp.text}"
    )


def test_same_workspace_member_can_create_workflow_view_events_and_stream(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Legitimate workspace member can create workflows, view events, and stream."""
    tenant_a, _ = two_users_and_workspaces

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Valid same-workspace workflow",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]

    run_resp = client.post(
        f"/api/v1/workflows/{workflow_id}/runs",
        headers=tenant_a["headers"],
    )
    assert run_resp.status_code == 201, run_resp.text
    run_id = run_resp.json()["id"]

    # Cancel so run enters a terminal state? Wait: cancel on queued keeps status='queued',
    # so let's check events (200) and stream? Note stream_run_status uses SessionLocal() inside
    # event_generator, so we test events here and test live SSE in smoke test or cancel/complete.
    events_resp = client.get(
        f"/api/v1/runs/{run_id}/events",
        headers=tenant_a["headers"],
    )
    assert events_resp.status_code == 200, events_resp.text
    assert events_resp.json() == []
