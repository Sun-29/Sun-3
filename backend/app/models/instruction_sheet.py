"""Instruction sheet model — the single source of truth for all downstream processes."""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKey, utcnow


class InstructionStatus(str, enum.Enum):
    """Instruction sheet workflow status."""

    DRAFT = "DRAFT"
    IN_REVIEW = "IN_REVIEW"
    CONFIRMED = "CONFIRMED"
    REVISING = "REVISING"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


STATUS_LABELS_IS: dict[InstructionStatus, str] = {
    InstructionStatus.DRAFT: "草稿",
    InstructionStatus.IN_REVIEW: "等待确认",
    InstructionStatus.CONFIRMED: "已确认",
    InstructionStatus.REVISING: "修改中",
    InstructionStatus.REJECTED: "已驳回",
    InstructionStatus.CANCELLED: "已取消",
}


class InstructionSheet(Base, UUIDPrimaryKey, TimestampMixin):
    """Instruction sheet master record — identity, status, and version pointer only.

    Business content lives in instruction_versions.
    """

    __tablename__ = "instruction_sheets"
    __table_args__ = (
        Index(
            "uq_instruction_sheets_development",
            "development_item_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    instruction_no: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
    )
    development_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("development_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[InstructionStatus] = mapped_column(
        SAEnum(
            InstructionStatus,
            name="instruction_status",
            native_enum=False,
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=False,
        default=InstructionStatus.DRAFT,
        index=True,
    )
    current_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("instruction_versions.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
    )
    confirmed_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("instruction_versions.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
    )

    # Audit trail
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Soft delete
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    # Relationships
    development_item = relationship("DevelopmentItem", lazy="selectin")
    customer = relationship("Customer", lazy="selectin")

    def __repr__(self) -> str:
        return f"<InstructionSheet(id={self.id}, no={self.instruction_no})>"
