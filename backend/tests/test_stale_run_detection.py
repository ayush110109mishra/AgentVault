from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import Run


def test_stale_runs_endpoint_detects_only_runs_stuck_past_threshold(
    client: TestClient,
    db_session: Session,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """GET /api/v1/runs/stale returns runs in 'running' older than threshold_minutes."""
    tenant_a, _ = two_users_and_workspaces

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Stale run detection test",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201, wf_resp.text
    workflow_id = wf_resp.json()["id"]

    now = datetime.now(timezone.utc)
    stale_run = Run(
        workflow_id=workflow_id,
        status="running",
        started_at=now - timedelta(minutes=15),
    )
    fresh_run = Run(
        workflow_id=workflow_id,
        status="running",
        started_at=now - timedelta(minutes=2),
    )
    db_session.add_all([stale_run, fresh_run])
    db_session.commit()
    db_session.refresh(stale_run)
    db_session.refresh(fresh_run)

    resp = client.get("/api/v1/runs/stale?threshold_minutes=10")
    assert resp.status_code == 200, resp.text
    stale_ids = [r["id"] for r in resp.json()]
    assert stale_ids == [stale_run.id]
