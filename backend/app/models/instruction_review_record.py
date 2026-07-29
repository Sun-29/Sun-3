"""Instruction review record model."""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import UUIDPrimaryKey, utcnow


class ReviewAction(str, enum.Enum):
    SUBMITTED = "SUBMITTED"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    REVISION_STARTED = "REVISION_STARTED"
    CANCELLED = "CANCELLED"


ACTION_LABELS: dict[ReviewAction, str] = {
    ReviewAction.SUBMITTED: "提交确认",
    ReviewAction.CONFIRMED: "已确认",
    ReviewAction.REJECTED: "已驳回",
    ReviewAction.REVISION_STARTED: "创建修订",
    ReviewAction.CANCELLED: "已取消",
}


class InstructionReviewRecord(Base, UUIDPrimaryKey):
    """Append-only review history — never updated or deleted."""

    __tablename__ = "instruction_review_records"

    instruction_sheet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("instruction_sheets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    instruction_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("instruction_versions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[ReviewAction] = mapped_column(
        SAEnum(
            ReviewAction,
            name="review_action",
            native_enum=False,
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=False,
        index=True,
    )
    from_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    to_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    comment: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
    )
    actor_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationship
    instruction_sheet = relationship(
        "InstructionSheet", lazy="selectin", foreign_keys=[instruction_sheet_id]
    )
    instruction_version = relationship(
        "InstructionVersion", lazy="selectin", foreign_keys=[instruction_version_id]
    )

    def __repr__(self) -> str:
        return (
            f"<ReviewRecord(id={self.id}, action={self.action}, "
            f"sheet={self.instruction_sheet_id})>"
        )
