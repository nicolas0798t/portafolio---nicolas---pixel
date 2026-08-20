"""Seed demo accounts and ingest synthetic fixtures.

All accounts and documents created here are clearly fictitious. No patient
data is created, ever.

Usage:
    python scripts/seed.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import dispose_engine, get_session_factory  # noqa: E402
from app.models.enums import UserRole, UserStatus, VerificationStatus  # noqa: E402
from app.models.user import (  # noqa: E402
    Physician,
    PhysicianVerification,
    User,
)
from app.providers.registry import get_provider_registry  # noqa: E402
from app.schemas.evidence import EvidenceSearchRequest  # noqa: E402
from app.services.evidence_service import EvidenceService  # noqa: E402

DEMO_PASSWORD = "MedvantaDemo123!"

DEMO_USERS = [
    ("admin@medvanta.demo", "Ada", "Reyes", UserRole.ADMIN),
    ("physician@medvanta.demo", "Alex", "Morgan", UserRole.PHYSICIAN),
    ("reviewer@medvanta.demo", "Rita", "Vance", UserRole.REVIEWER),
    ("researcher@medvanta.demo", "Remy", "Sol", UserRole.RESEARCHER),
    ("viewer@medvanta.demo", "Vera", "Lim", UserRole.VIEWER),
]

SEED_QUERIES = [
    "fever headache rash",
    "sepsis early recognition",
    "meningitis clinical features",
]


async def seed_users(session: AsyncSession) -> None:
    for email, first_name, last_name, role in DEMO_USERS:
        existing = (
            (await session.execute(select(User).where(User.email == email)))
            .scalars()
            .first()
        )
        if existing is not None:
            continue
        user = User(
            email=email,
            password_hash=hash_password(DEMO_PASSWORD),
            first_name=first_name,
            last_name=last_name,
            role=role,
            status=UserStatus.ACTIVE,
        )
        session.add(user)
        await session.flush()
        if role in (UserRole.PHYSICIAN, UserRole.REVIEWER):
            physician = Physician(
                user_id=user.id,
                specialty="Internal Medicine",
                license_number="DEMO-VERIFIED-PHYSICIAN",
                license_country="XX",
                verification_status=VerificationStatus.VERIFIED,
            )
            session.add(physician)
            await session.flush()
            session.add(
                PhysicianVerification(
                    physician_id=physician.id,
                    status=VerificationStatus.VERIFIED,
                    method="DEMO_SEED",
                    notes="Demo verification for the development environment.",
                )
            )
        print(f"created user {email} ({role.value})")


async def seed_evidence(session: AsyncSession) -> None:
    service = EvidenceService(session, get_provider_registry())
    for query in SEED_QUERIES:
        response, total = await service.search(
            EvidenceSearchRequest(query=query, page=1, page_size=20)
        )
        print(f"ingested {len(response.results)}/{total} documents for '{query}'")


async def main() -> None:
    factory = get_session_factory()
    async with factory() as session:
        await seed_users(session)
        await seed_evidence(session)
        await session.commit()
    await dispose_engine()
    print("Seed complete. Demo password:", DEMO_PASSWORD)


if __name__ == "__main__":
    asyncio.run(main())
