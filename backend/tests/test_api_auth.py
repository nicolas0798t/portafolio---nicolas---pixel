from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import UserRole
from tests.conftest import TEST_PASSWORD, auth_headers, create_user


async def test_health_endpoints_report_environment(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "Research / Development Environment" in body["environment"]

    db_response = await client.get("/health/db")
    assert db_response.json()["database"] == "ok"

    providers = await client.get("/health/providers")
    assert providers.status_code == 200
    assert providers.json()["providers"]


async def test_login_returns_token_and_me_returns_profile(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(
        session,
        email="doc@medvanta.dev",
        role=UserRole.PHYSICIAN,
        verified_physician=True,
    )
    headers = await auth_headers(client, "doc@medvanta.dev")
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "doc@medvanta.dev"
    assert me.json()["meta"]["verified_physician"] is True


async def test_login_with_wrong_password_uses_the_error_envelope(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(session, email="user@medvanta.dev", role=UserRole.VIEWER)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "user@medvanta.dev", "password": f"{TEST_PASSWORD}-wrong"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


async def test_protected_route_requires_authentication(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


async def test_audit_log_is_restricted_to_admins_and_reviewers(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(session, email="viewer@medvanta.dev", role=UserRole.VIEWER)
    headers = await auth_headers(client, "viewer@medvanta.dev")
    response = await client.get("/api/v1/audit", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_audit_log_records_login_for_admins(
    client: AsyncClient, session: AsyncSession
) -> None:
    await create_user(session, email="admin@medvanta.dev", role=UserRole.ADMIN)
    headers = await auth_headers(client, "admin@medvanta.dev")
    response = await client.get("/api/v1/audit", headers=headers)
    assert response.status_code == 200
    actions = [entry["action"] for entry in response.json()["data"]]
    assert "LOGIN" in actions


async def test_secure_headers_are_applied(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Request-ID"]
