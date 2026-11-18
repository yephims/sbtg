"""Модели БД: пользователи, объекты, смены, фото, магические токены."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

try:
    from enum import StrEnum  # Python 3.11+
except ImportError:  # pragma: no cover
    class StrEnum(str, Enum):  # type: ignore[misc,no-redef]  # noqa: UP042
        """Fallback StrEnum for Python < 3.11: str() returns the value, as in 3.11+."""

        def __str__(self) -> str:
            return str(self.value)

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class UserRole(StrEnum):
    WORKER = "worker"
    MANAGER = "manager"
    ADMIN = "admin"


class ShiftStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    AUTO_CLOSED = "auto_closed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BIGINT, unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", native_enum=False),
        default=UserRole.WORKER,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    hourly_rate: Mapped[float] = mapped_column(
        Numeric(10, 2), nullable=False, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    shifts: Mapped[list[WorkShift]] = relationship(
        back_populates="user",
        cascade="save-update, merge",
        foreign_keys="WorkShift.user_id",
    )
    magic_tokens: Mapped[list[MagicToken]] = relationship(
        back_populates="user", cascade="save-update, merge"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User(id={self.id}, telegram_id={self.telegram_id}, role={self.role})>"


class Site(Base):
    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    shifts: Mapped[list[WorkShift]] = relationship(
        back_populates="site", cascade="save-update, merge"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Site(id={self.id}, name={self.name})>"


class WorkShift(Base):
    __tablename__ = "work_shifts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    site_id: Mapped[int] = mapped_column(
        ForeignKey("sites.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    start_lat: Mapped[float | None] = mapped_column(nullable=True)
    start_lon: Mapped[float | None] = mapped_column(nullable=True)
    end_lat: Mapped[float | None] = mapped_column(nullable=True)
    end_lon: Mapped[float | None] = mapped_column(nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ShiftStatus] = mapped_column(
        Enum(ShiftStatus, name="shift_status", native_enum=False),
        default=ShiftStatus.ACTIVE,
        nullable=False,
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    close_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_manually_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    edited_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="shifts", foreign_keys=[user_id])
    site: Mapped[Site] = relationship(back_populates="shifts")
    photos: Mapped[list[ShiftPhoto]] = relationship(
        back_populates="shift", cascade="save-update, merge"
    )

    __table_args__ = (
        Index(
            "ix_work_shifts_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=(closed_at.is_(None)),
        ),
        Index("ix_work_shifts_start_time", "start_time"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<WorkShift(id={self.id}, user_id={self.user_id}, status={self.status})>"


class ShiftPhoto(Base):
    __tablename__ = "shift_photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shift_id: Mapped[int] = mapped_column(
        ForeignKey("work_shifts.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    tg_file_id: Mapped[str] = mapped_column(String(255), nullable=False)
    local_path: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    shift: Mapped[WorkShift] = relationship(back_populates="photos")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ShiftPhoto(id={self.id}, shift_id={self.shift_id})>"


class MagicToken(Base):
    __tablename__ = "magic_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="magic_tokens")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<MagicToken(id={self.id}, user_id={self.user_id})>"
