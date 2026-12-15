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


def test_complete_end_to_end_workflow_execution(
    client: TestClient,
    db_session: Session,
) -> None:
    """End-to-end: register -> workspace -> workflow -> approve -> run -> execute -> events -> completed."""
    original_session_local = worker_tasks.SessionLocal
    original_arq_pool = getattr(app.state, "arq_pool", None)
    stub_queue = _StubQueue()

    worker_tasks.SessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_session.get_bind()
    )
    app.state.arq_pool = stub_queue

    try:
        # 1. Register a user
        reg_resp = client.post(
            "/api/v1/auth/register",
            json={"email": "e2e_user@example.com", "password": "e2epassword123"},
        )
        assert reg_resp.status_code == 201, reg_resp.text
        headers: dict[str, str] = {
            "Authorization": f"Bearer {reg_resp.json()['access_token']}"
        }

        # 2. Create a workspace
        ws_resp = client.post(
            "/api/v1/workspaces",
            json={"name": "E2E Integration Workspace"},
            headers=headers,
        )
        assert ws_resp.status_code == 201, ws_resp.text
        workspace_id = ws_resp.json()["id"]

        # 3. Create a workflow requiring approval
        wf_resp = client.post(
            "/api/v1/workflows",
            json={
                "goal": "End-to-end validated plan execution",
                "workspace_id": workspace_id,
                "requires_approval": True,
            },
            headers=headers,
        )
        assert wf_resp.status_code == 201, wf_resp.text
        workflow_id = wf_resp.json()["id"]
        assert wf_resp.json()["status"] == "awaiting_approval"

        # 4. Approve the workflow
        app_resp = client.post(
            f"/api/v1/workflows/{workflow_id}/approvals",
            json={"decision": "approved", "reason": "E2E validation"},
            headers=headers,
        )
        assert app_resp.status_code == 201, app_resp.text
        assert app_resp.json()["decision"] == "approved"

        # 5. Create a run
        run_resp = client.post(
            f"/api/v1/workflows/{workflow_id}/runs",
            headers=headers,
        )
        assert run_resp.status_code == 201, run_resp.text
        run_id = run_resp.json()["id"]
        assert run_resp.json()["status"] == "queued"

        # 6. Execute the run
        exec_resp = client.post(
            f"/api/v1/runs/{run_id}/execute",
            headers=headers,
        )
        assert exec_resp.status_code == 200, exec_resp.text
        assert exec_resp.json()["status"] == "running"
        assert stub_queue.enqueued_run_ids == [run_id]

        # 7. Run worker task deterministically in-thread to avoid SQLite StaticPool race
        asyncio.run(worker_tasks.execute_run_task({}, run_id, delay_seconds=0.05))

        poll_resp = client.get(f"/api/v1/runs/{run_id}", headers=headers)
        assert poll_resp.status_code == 200, poll_resp.text
        final_run: dict[str, Any] = poll_resp.json()
        assert final_run["status"] == "completed", f"Unexpected final run: {final_run}"
        assert final_run["completed_at"] is not None

        # 8. Verify events were logged throughout
        events_resp = client.get(
            f"/api/v1/runs/{run_id}/events", headers=headers
        )
        assert events_resp.status_code == 200, events_resp.text
        event_types = [e["event_type"] for e in events_resp.json()]
        assert "queued_for_execution" in event_types
        assert "started" in event_types
        assert "completed" in event_types
    finally:
        worker_tasks.SessionLocal = original_session_local
        app.state.arq_pool = original_arq_pool
