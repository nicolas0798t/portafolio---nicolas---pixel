import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx
from app.ingestion.hashing import hash_identifier
from app.models.audit import AuditLog
from app.models.enums import AuditAction


class AuditService:
    """Append-only audit trail. Never stores raw IPs or patient data."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self,
        *,
        action: AuditAction,
        resource: str,
        user_id: uuid.UUID | None = None,
        resource_id: str | None = None,
        client_ip: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            user_id=user_id,
            action=action,
            resource=resource,
            resource_id=resource_id,
            ip_hash=hash_identifier(client_ip) if client_ip else None,
            request_id=request_id_ctx.get(),
            audit_metadata=metadata or {},
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def list_entries(
        self,
        *,
        action: AuditAction | None = None,
        user_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditLog], int]:
        stmt = select(AuditLog)
        if action is not None:
            stmt = stmt.where(AuditLog.action == action)
        if user_id is not None:
            stmt = stmt.where(AuditLog.user_id == user_id)
        total = len((await self.session.execute(stmt)).scalars().all())
        rows = await self.session.execute(
            stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
        )
        return list(rows.scalars().all()), total
