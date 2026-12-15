from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient
from jose import jwt

from app.core.security import ALGORITHM, create_access_token


def test_missing_authorization_header_returns_401(client: TestClient) -> None:
    """Protected endpoint rejects requests with no Authorization header."""
    resp = client.get("/api/v1/workspaces")
    assert resp.status_code == 401, resp.text


def test_malformed_token_returns_401(client: TestClient) -> None:
    """Protected endpoint rejects a garbage/malformed Bearer token."""
    resp = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": "Bearer not-a-valid-jwt-token"},
    )
    assert resp.status_code == 401, resp.text


def test_token_signed_with_wrong_secret_returns_401(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Protected endpoint rejects a JWT signed with a different secret key."""
    _ = two_users_and_workspaces
    bad_payload = {
        "sub": "1",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
    }
    forged_token = jwt.encode(bad_payload, "wrong-secret-key", algorithm=ALGORITHM)
    resp = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {forged_token}"},
    )
    assert resp.status_code == 401, resp.text


def test_expired_token_returns_401(
    client: TestClient,
    two_users_and_workspaces: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Protected endpoint rejects an expired JWT token."""
    _ = two_users_and_workspaces
    expired_token = create_access_token(
        subject="1",
        expires_delta=timedelta(minutes=-5),
    )
    resp = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert resp.status_code == 401, resp.text
