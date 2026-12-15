from collections.abc import Callable, Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.models import Base
from app.database.session import get_db
from main import app, limiter


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create an isolated in-memory SQLite database session per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the isolated test DB with rate-limit state reset."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    limiter.reset()
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        limiter.reset()


@pytest.fixture()
def create_user_and_workspace(
    client: TestClient,
) -> Callable[[str, str], dict[str, Any]]:
    """Factory fixture to register a user and create their own workspace."""

    def _create(email: str, workspace_name: str) -> dict[str, Any]:
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "testpassword123"},
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        ws = client.post(
            "/api/v1/workspaces",
            json={"name": workspace_name},
            headers=headers,
        )
        assert ws.status_code == 201, ws.text
        return {
            "email": email,
            "token": token,
            "headers": headers,
            "workspace": ws.json(),
        }

    return _create


@pytest.fixture()
def two_users_and_workspaces(
    create_user_and_workspace: Callable[[str, str], dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Create two separate users in two separate workspaces."""
    tenant_a = create_user_and_workspace("user_a@example.com", "Workspace A")
    tenant_b = create_user_and_workspace("user_b@example.com", "Workspace B")
    return tenant_a, tenant_b
