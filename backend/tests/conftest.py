"""Test configuration.

Tests run against an in-memory SQLite database and mock providers; no external
network call and no real medical source is ever contacted.
"""

import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite://")
os.environ.setdefault("MOCK_EXTERNAL_SERVICES", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("JWT_SECRET", "test-secret-not-used-in-any-environment")
os.environ.setdefault("WHO_ENABLED", "false")

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.api.dependencies import db_session  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.models.enums import UserRole, UserStatus, VerificationStatus  # noqa: E402
from app.models.user import Physician, User  # noqa: E402

TEST_PASSWORD = "TestPassword123!"


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    async with factory() as db:
        yield db
    await engine.dispose()


@pytest.fixture
async def client(session: AsyncSession) -> AsyncIterator[AsyncClient]:
    async def override() -> AsyncIterator[AsyncSession]:
        yield session

    fastapi_app.dependency_overrides[db_session] = override
    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    fastapi_app.dependency_overrides.clear()


async def create_user(
    session: AsyncSession,
    *,
    email: str,
    role: UserRole,
    verified_physician: bool | None = None,
) -> User:
    user = User(
        email=email,
        password_hash=hash_password(TEST_PASSWORD),
        first_name="Demo",
        last_name="Account",
        role=role,
        status=UserStatus.ACTIVE,
    )
    session.add(user)
    await session.flush()
    if verified_physician is not None:
        session.add(
            Physician(
                user_id=user.id,
                specialty="Internal Medicine",
                verification_status=(
                    VerificationStatus.VERIFIED
                    if verified_physician
                    else VerificationStatus.PENDING
                ),
            )
        )
        await session.flush()
    return user


async def login(client: AsyncClient, email: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]["access_token"]


async def auth_headers(client: AsyncClient, email: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {await login(client, email)}"}
