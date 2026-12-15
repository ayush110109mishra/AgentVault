from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.database.session import get_db
from main import app


class _FailingQueue:
    """In-test ARQ pool stub that raises on enqueue_job."""

    async def enqueue_job(self, func_name: str, run_id: int) -> None:
        raise RuntimeError("Redis connection lost during enqueue")


def test_db_failure_returns_500_without_leaking_stack_trace(
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Simulated DB outage returns 500 Internal Server Error without traceback leak."""
    tenant_a, _ = two_users_and_workspaces
    previous_override = app.dependency_overrides.get(get_db)

    class _BrokenSession:
        def query(self, *args: Any, **kwargs: Any) -> Any:
            raise OperationalError("SELECT 1", {}, Exception("DB down"))

    def _broken_db():
        yield _BrokenSession()

    app.dependency_overrides[get_db] = _broken_db
    try:
        safe_client = TestClient(app, raise_server_exceptions=False)
        resp = safe_client.get("/api/v1/workspaces", headers=tenant_a["headers"])
        assert resp.status_code == 500, resp.text
        assert "Traceback" not in resp.text
        assert "OperationalError" not in resp.text
    finally:
        if previous_override is not None:
            app.dependency_overrides[get_db] = previous_override
        else:
            app.dependency_overrides.pop(get_db, None)


def test_arq_dispatch_failure_marks_run_dispatch_failed_and_returns_503(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """When ARQ enqueue fails, run is marked 'dispatch_failed' (not left 'queued') and returns 503."""
    tenant_a, _ = two_users_and_workspaces
    original_arq_pool = getattr(app.state, "arq_pool", None)
    app.state.arq_pool = _FailingQueue()

    try:
        wf_resp = client.post(
            "/api/v1/workflows",
            json={
                "goal": "Dispatch failure test",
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

        exec_resp = client.post(
            f"/api/v1/runs/{run_id}/execute",
            headers=tenant_a["headers"],
        )
        assert exec_resp.status_code == 503, exec_resp.text

        get_resp = client.get(f"/api/v1/runs/{run_id}", headers=tenant_a["headers"])
        assert get_resp.status_code == 200, get_resp.text
        assert get_resp.json()["status"] == "dispatch_failed"

        events_resp = client.get(
            f"/api/v1/runs/{run_id}/events", headers=tenant_a["headers"]
        )
        assert events_resp.status_code == 200, events_resp.text
        assert [e["event_type"] for e in events_resp.json()] == ["dispatch_failed"]
    finally:
        app.state.arq_pool = original_arq_pool
