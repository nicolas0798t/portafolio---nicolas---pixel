import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AuditAction


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None = None
    action: AuditAction
    resource: str
    resource_id: str | None = None
    request_id: str | None = None
    audit_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
