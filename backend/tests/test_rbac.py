from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import User, WorkspaceMember


def test_member_role_cannot_approve_or_reject_workflow_while_owner_can(
    client: TestClient,
    db_session: Session,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Only workspace members with role='owner' can approve/reject workflows (role='member' gets 403)."""
    tenant_a, tenant_b = two_users_and_workspaces
    workspace_id = tenant_a["workspace"]["id"]

    # Add User B to Workspace A explicitly with role="member"
    user_b = db_session.query(User).filter(User.email == tenant_b["email"]).first()
    assert user_b is not None
    db_session.add(
        WorkspaceMember(
            workspace_id=workspace_id,
            user_id=user_b.id,
            role="member",
        )
    )
    db_session.commit()

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "RBAC owner-only approval check",
            "workspace_id": workspace_id,
            "requires_approval": True,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]

    # Member (User B) cannot approve or reject
    member_approve = client.post(
        f"/api/v1/workflows/{workflow_id}/approvals",
        json={"decision": "approved", "reason": "Member attempt"},
        headers=tenant_b["headers"],
    )
    assert member_approve.status_code == 403, member_approve.text

    member_reject = client.post(
        f"/api/v1/workflows/{workflow_id}/approvals",
        json={"decision": "rejected", "reason": "Member reject attempt"},
        headers=tenant_b["headers"],
    )
    assert member_reject.status_code == 403, member_reject.text

    # Owner (User A) can approve
    owner_approve = client.post(
        f"/api/v1/workflows/{workflow_id}/approvals",
        json={"decision": "approved", "reason": "Owner approval"},
        headers=tenant_a["headers"],
    )
    assert owner_approve.status_code == 201, owner_approve.text
    assert owner_approve.json()["decision"] == "approved"
