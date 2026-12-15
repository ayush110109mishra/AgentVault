from fastapi.testclient import TestClient


def test_auth_login_rate_limit_triggers_429_and_is_per_ip(client: TestClient) -> None:
    """POST /auth/login enforces 5/minute per-IP across distinct emails."""
    statuses: list[int] = []
    sixth_headers: dict[str, str] = {}

    for i in range(6):
        # Different emails from the same IP to verify per-IP (not per-user) scoping
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": f"user{i}@example.com", "password": "wrongpassword"},
        )
        statuses.append(resp.status_code)
        if i == 5:
            sixth_headers = {k.lower(): v for k, v in resp.headers.items()}

    assert statuses[:5] == [401, 401, 401, 401, 401], statuses
    assert statuses[5] == 429, statuses
    # Note: slowapi has headers_enabled=False by default, so Retry-After /
    # X-RateLimit-* headers are not injected unless headers_enabled=True.
    assert "x-request-id" in sixth_headers
