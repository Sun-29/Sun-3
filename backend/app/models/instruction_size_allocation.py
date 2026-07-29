"""Instruction size allocation model."""

import uuid
from typing import Optional

from sqlalchemy import Integer, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import UUIDPrimaryKey


class InstructionSizeAllocation(Base, UUIDPrimaryKey):
    """Size and quantity allocation for a specific instruction version.

    Size labels are stored as strings to support formats like 35, 35.5, 6W, 7M.
    """

    __tablename__ = "instruction_size_allocations"

    instruction_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("instruction_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    size_label: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # Relationship
    instruction_version = relationship(
        "InstructionVersion", lazy="selectin", foreign_keys=[instruction_version_id]
    )

    def __repr__(self) -> str:
        return (
            f"<SizeAllocation(id={self.id}, size={self.size_label}, qty={self.quantity})>"
        )
