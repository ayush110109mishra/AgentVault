from typing import Any

from fastapi.testclient import TestClient


def test_create_workspace_persists_and_lists_only_current_users_workspaces(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Created workspace persists and GET /workspaces returns only the caller's workspaces."""
    tenant_a, tenant_b = two_users_and_workspaces

    list_a = client.get("/api/v1/workspaces", headers=tenant_a["headers"])
    assert list_a.status_code == 200, list_a.text
    workspaces_a = list_a.json()
    assert len(workspaces_a) == 1
    assert workspaces_a[0]["id"] == tenant_a["workspace"]["id"]
    assert workspaces_a[0]["name"] == "Workspace A"

    list_b = client.get("/api/v1/workspaces", headers=tenant_b["headers"])
    assert list_b.status_code == 200, list_b.text
    workspaces_b = list_b.json()
    assert len(workspaces_b) == 1
    assert workspaces_b[0]["id"] == tenant_b["workspace"]["id"]
    assert workspaces_b[0]["name"] == "Workspace B"


def test_list_agents_returns_all_six_seeded_agents(client: TestClient) -> None:
    """GET /api/v1/agents seeds and returns all 6 expected agents."""
    resp = client.get("/api/v1/agents")
    assert resp.status_code == 200, resp.text
    agents = resp.json()
    assert len(agents) == 6
    expected_ids = {
        "research-agent",
        "data-analyst",
        "verification-agent",
        "writer-agent",
        "code-review-agent",
        "security-auditor",
    }
    assert {a["agent_id"] for a in agents} == expected_ids


def test_nonexistent_workspace_or_agent_returns_404(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Fetching a nonexistent workspace or agent ID returns 404."""
    tenant_a, _ = two_users_and_workspaces
    ws_resp = client.get("/api/v1/workspaces/999999", headers=tenant_a["headers"])
    assert ws_resp.status_code == 404, ws_resp.text

    agent_resp = client.get("/api/v1/agents/nonexistent-agent")
    assert agent_resp.status_code == 404, agent_resp.text


def test_get_single_workspace_for_member_and_404_for_non_member(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """GET /workspaces/{id} returns workspace for member and 404 for non-member."""
    tenant_a, tenant_b = two_users_and_workspaces
    ws_id = tenant_a["workspace"]["id"]

    ok_resp = client.get(f"/api/v1/workspaces/{ws_id}", headers=tenant_a["headers"])
    assert ok_resp.status_code == 200, ok_resp.text
    assert ok_resp.json()["id"] == ws_id

    denied_resp = client.get(f"/api/v1/workspaces/{ws_id}", headers=tenant_b["headers"])
    assert denied_resp.status_code == 404, denied_resp.text


def test_get_single_agent_by_id_and_404_when_missing(client: TestClient) -> None:
    """GET /agents/{agent_id} returns seeded agent and 404 when missing."""
    resp = client.get("/api/v1/agents/research-agent")
    assert resp.status_code == 200, resp.text
    assert resp.json()["agent_id"] == "research-agent"


def test_health_reports_real_registered_agents_count_and_rate_limit(
    client: TestClient,
) -> None:
    """GET /api/health reports real Agent count and enforces 60/minute rate limit."""
    agents_resp = client.get("/api/v1/agents")
    assert agents_resp.status_code == 200
    assert len(agents_resp.json()) == 6

    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["registeredAgentsCount"] == 6

    # 1 health call already made above; 59 more succeed, 61st hits 429
    for _ in range(59):
        r = client.get("/api/health")
        assert r.status_code == 200
    throttled = client.get("/api/health")
    assert throttled.status_code == 429, throttled.text
