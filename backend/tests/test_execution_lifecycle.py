import asyncio
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import app.workers.tasks as worker_tasks
from main import app


class _StubQueue:
    """In-test ARQ pool stub capturing enqueued run IDs for deterministic execution."""

    def __init__(self) -> None:
        self.enqueued_run_ids: list[int] = []

    async def enqueue_job(self, func_name: str, run_id: int) -> None:
        if func_name != "execute_run_task":
            raise ValueError(f"Unexpected job: {func_name}")
        self.enqueued_run_ids.append(run_id)


def test_execution_lifecycle_completes_and_logs_events_in_order(
    client: TestClient,
    db_session: Session,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Approved workflow -> queued run -> execute -> completed with ordered events."""
    tenant_a, _ = two_users_and_workspaces
    original_session_local = worker_tasks.SessionLocal
    original_arq_pool = getattr(app.state, "arq_pool", None)
    stub_queue = _StubQueue()

    worker_tasks.SessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_session.get_bind()
    )
    app.state.arq_pool = stub_queue

    try:
        wf_resp = client.post(
            "/api/v1/workflows",
            json={
                "goal": "Lifecycle completion test",
                "workspace_id": tenant_a["workspace"]["id"],
                "requires_approval": True,
            },
            headers=tenant_a["headers"],
        )
        assert wf_resp.status_code == 201, wf_resp.text
        workflow_id = wf_resp.json()["id"]

        app_resp = client.post(
            f"/api/v1/workflows/{workflow_id}/approvals",
            json={"decision": "approved", "reason": "Approved for run"},
            headers=tenant_a["headers"],
        )
        assert app_resp.status_code == 201, app_resp.text

        run_resp = client.post(
            f"/api/v1/workflows/{workflow_id}/runs",
            headers=tenant_a["headers"],
        )
        assert run_resp.status_code == 201, run_resp.text
        run_id = run_resp.json()["id"]
        assert run_resp.json()["status"] == "queued"

        exec_resp = client.post(
            f"/api/v1/runs/{run_id}/execute",
            headers=tenant_a["headers"],
        )
        assert exec_resp.status_code == 200, exec_resp.text
        assert exec_resp.json()["status"] == "running"
        assert stub_queue.enqueued_run_ids == [run_id]

        asyncio.run(worker_tasks.execute_run_task({}, run_id, delay_seconds=0.05))

        final_resp = client.get(f"/api/v1/runs/{run_id}", headers=tenant_a["headers"])
        assert final_resp.status_code == 200, final_resp.text
        assert final_resp.json()["status"] == "completed"

        events_resp = client.get(
            f"/api/v1/runs/{run_id}/events", headers=tenant_a["headers"]
        )
        assert events_resp.status_code == 200, events_resp.text
        event_types = [e["event_type"] for e in events_resp.json()]
        assert event_types == ["queued_for_execution", "started", "completed"]
    finally:
        worker_tasks.SessionLocal = original_session_local
        app.state.arq_pool = original_arq_pool


def test_execution_cancel_path_marks_run_cancelled(
    client: TestClient,
    db_session: Session,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Execute -> cancel -> worker stops with status 'cancelled' and logs 'cancelled' event."""
    tenant_a, _ = two_users_and_workspaces
    original_session_local = worker_tasks.SessionLocal
    original_arq_pool = getattr(app.state, "arq_pool", None)
    stub_queue = _StubQueue()

    worker_tasks.SessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_session.get_bind()
    )
    app.state.arq_pool = stub_queue

    try:
        wf_resp = client.post(
            "/api/v1/workflows",
            json={
                "goal": "Lifecycle cancel test",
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

        exec_resp = client.post(
            f"/api/v1/runs/{run_id}/execute",
            headers=tenant_a["headers"],
        )
        assert exec_resp.status_code == 200, exec_resp.text

        cancel_resp = client.post(
            f"/api/v1/runs/{run_id}/cancel",
            headers=tenant_a["headers"],
        )
        assert cancel_resp.status_code == 200, cancel_resp.text
        assert cancel_resp.json()["cancel_requested"] is True

        asyncio.run(worker_tasks.execute_run_task({}, run_id, delay_seconds=0.05))

        final_resp = client.get(f"/api/v1/runs/{run_id}", headers=tenant_a["headers"])
        assert final_resp.status_code == 200, final_resp.text
        assert final_resp.json()["status"] == "cancelled"
        assert final_resp.json()["cancel_requested"] is True

        events_resp = client.get(
            f"/api/v1/runs/{run_id}/events", headers=tenant_a["headers"]
        )
        assert events_resp.status_code == 200, events_resp.text
        event_types = [e["event_type"] for e in events_resp.json()]
        assert "cancel_requested" in event_types
        assert "cancelled" in event_types
    finally:
        worker_tasks.SessionLocal = original_session_local
        app.state.arq_pool = original_arq_pool


def test_audit_logs_require_auth_paginate_and_record_user_id(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Audit logs require auth, paginate, scope to current_user, and record user_id on run.cancel."""
    tenant_a, tenant_b = two_users_and_workspaces

    unauth = client.get("/api/v1/audit-logs")
    assert unauth.status_code == 401, unauth.text

    wf_resp = client.post(
        "/api/v1/workflows",
        json={
            "goal": "Audit scope test",
            "workspace_id": tenant_a["workspace"]["id"],
            "requires_approval": False,
        },
        headers=tenant_a["headers"],
    )
    assert wf_resp.status_code == 201
    run_resp = client.post(
        f"/api/v1/workflows/{wf_resp.json()['id']}/runs",
        headers=tenant_a["headers"],
    )
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    cancel_resp = client.post(
        f"/api/v1/runs/{run_id}/cancel",
        headers=tenant_a["headers"],
    )
    assert cancel_resp.status_code == 200

    a_logs = client.get(
        "/api/v1/audit-logs?action=run.cancel&limit=10&offset=0",
        headers=tenant_a["headers"],
    )
    assert a_logs.status_code == 200, a_logs.text
    rows = a_logs.json()
    assert len(rows) == 1
    assert rows[0]["user_id"] == tenant_a["workspace"]["owner_id"]
    assert rows[0]["resource_id"] == str(run_id)

    b_logs = client.get(
        "/api/v1/audit-logs?action=run.cancel",
        headers=tenant_b["headers"],
    )
    assert b_logs.status_code == 200, b_logs.text
    assert b_logs.json() == []
