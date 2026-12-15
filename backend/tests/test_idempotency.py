import asyncio
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import app.workers.tasks as worker_tasks
from main import app


class _RecordingQueue:
    """In-test ARQ pool stub recording every enqueue call."""

    def __init__(self) -> None:
        self.enqueued_run_ids: list[int] = []

    async def enqueue_job(self, func_name: str, run_id: int) -> None:
        self.enqueued_run_ids.append(run_id)


def test_rapid_double_execute_runs_only_once(
    client: TestClient,
    db_session: Session,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Calling execute twice rapidly dispatches once and logs exactly one 'started' event."""
    tenant_a, _ = two_users_and_workspaces
    original_session_local = worker_tasks.SessionLocal
    original_arq_pool = getattr(app.state, "arq_pool", None)
    queue = _RecordingQueue()

    worker_tasks.SessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_session.get_bind()
    )
    app.state.arq_pool = queue

    try:
        wf_resp = client.post(
            "/api/v1/workflows",
            json={
                "goal": "Idempotency test workflow",
                "workspace_id": tenant_a["workspace"]["id"],
                "requires_approval": False,
            },
            headers=tenant_a["headers"],
        )
        assert wf_resp.status_code == 201, wf_resp.text

        run_resp = client.post(
            f"/api/v1/workflows/{wf_resp.json()['id']}/runs",
            headers=tenant_a["headers"],
        )
        assert run_resp.status_code == 201, run_resp.text
        run_id = run_resp.json()["id"]

        first_exec = client.post(
            f"/api/v1/runs/{run_id}/execute",
            headers=tenant_a["headers"],
        )
        second_exec = client.post(
            f"/api/v1/runs/{run_id}/execute",
            headers=tenant_a["headers"],
        )

        assert first_exec.status_code == 200, first_exec.text
        assert second_exec.status_code == 400, second_exec.text
        assert queue.enqueued_run_ids == [run_id]

        asyncio.run(worker_tasks.execute_run_task({}, run_id, delay_seconds=0.05))

        events_resp = client.get(
            f"/api/v1/runs/{run_id}/events",
            headers=tenant_a["headers"],
        )
        assert events_resp.status_code == 200, events_resp.text
        started_events = [
            e for e in events_resp.json() if e["event_type"] == "started"
        ]
        assert len(started_events) == 1
    finally:
        worker_tasks.SessionLocal = original_session_local
        app.state.arq_pool = original_arq_pool
