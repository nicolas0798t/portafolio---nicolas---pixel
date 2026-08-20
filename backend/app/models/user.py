import uuid
from datetime import date, datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import GUID, JSONBType
from app.models.enums import UserRole, UserStatus, VerificationStatus


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    first_name: Mapped[str] = mapped_column(String(120))
    last_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, native_enum=False, length=32), default=UserRole.VIEWER
    )
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, native_enum=False, length=32), default=UserStatus.ACTIVE
    )
    last_login: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    physician_profile: Mapped["Physician | None"] = relationship(
        back_populates="user", uselist=False, lazy="selectin"
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


class Physician(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Professional profile attached to a user account."""

    __tablename__ = "physicians"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    specialty: Mapped[str | None] = mapped_column(String(160), default=None)
    license_number: Mapped[str | None] = mapped_column(String(120), default=None)
    license_country: Mapped[str | None] = mapped_column(String(8), default=None)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, native_enum=False, length=32),
        default=VerificationStatus.PENDING,
    )

    user: Mapped[User] = relationship(back_populates="physician_profile")
    verifications: Mapped[list["PhysicianVerification"]] = relationship(
        back_populates="physician", order_by="PhysicianVerification.created_at"
    )

    @property
    def is_verified(self) -> bool:
        return self.verification_status == VerificationStatus.VERIFIED


class PhysicianVerification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "professional_verifications"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    physician_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("physicians.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, native_enum=False, length=32),
        default=VerificationStatus.PENDING,
    )
    method: Mapped[str] = mapped_column(String(64), default="MANUAL_REVIEW")
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    valid_until: Mapped[date | None] = mapped_column(default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    evidence_metadata: Mapped[dict] = mapped_column(JSONBType, default=dict)

    physician: Mapped[Physician] = relationship(back_populates="verifications")
