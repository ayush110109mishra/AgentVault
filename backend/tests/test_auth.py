from fastapi.testclient import TestClient


def test_register_valid_user_succeeds(client: TestClient) -> None:
    """Registering with valid email and password returns 201 and bearer token."""
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "valid_user@example.com", "password": "strongpassword123"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 10


def test_register_duplicate_email_fails(client: TestClient) -> None:
    """Registering with an already-registered email returns 400."""
    payload = {"email": "dup_user@example.com", "password": "strongpassword123"}
    first = client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201, first.text

    second = client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 400, second.text


def test_register_invalid_or_missing_fields_returns_422(client: TestClient) -> None:
    """Invalid email, short password, or missing fields return 422."""
    bad_email = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "strongpassword123"},
    )
    assert bad_email.status_code == 422, bad_email.text

    short_pw = client.post(
        "/api/v1/auth/register",
        json={"email": "shortpw@example.com", "password": "123"},
    )
    assert short_pw.status_code == 422, short_pw.text

    missing_pw = client.post(
        "/api/v1/auth/register",
        json={"email": "missingpw@example.com"},
    )
    assert missing_pw.status_code == 422, missing_pw.text


def test_login_valid_credentials_succeeds(client: TestClient) -> None:
    """Logging in with valid credentials returns 200 and a usable JWT token."""
    creds = {"email": "login_ok@example.com", "password": "strongpassword123"}
    reg = client.post("/api/v1/auth/register", json=creds)
    assert reg.status_code == 201, reg.text

    login = client.post("/api/v1/auth/login", json=creds)
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    assert login.json()["token_type"] == "bearer"

    ws_resp = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ws_resp.status_code == 200, ws_resp.text


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    """Logging in with wrong password returns 401."""
    client.post(
        "/api/v1/auth/register",
        json={"email": "wrongpw@example.com", "password": "strongpassword123"},
    )
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "wrongpw@example.com", "password": "incorrectpassword"},
    )
    assert resp.status_code == 401, resp.text


def test_login_nonexistent_email_returns_401(client: TestClient) -> None:
    """Logging in with nonexistent email returns 401 (not 404) to avoid email enumeration."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "strongpassword123"},
    )
    assert resp.status_code == 401, resp.text
