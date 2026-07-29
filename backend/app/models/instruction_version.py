"""Instruction version model — immutable business content snapshots."""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import UUIDPrimaryKey, utcnow


class VersionOrigin(str, enum.Enum):
    """How this version was created."""

    MANUAL = "MANUAL"
    DEVELOPMENT_COPY = "DEVELOPMENT_COPY"
    AI_DRAFT = "AI_DRAFT"
    REVISION_COPY = "REVISION_COPY"


class OutsoleSourceType(str, enum.Enum):
    OWN_MOLD = "OWN_MOLD"
    CUSTOMER_SUPPLIED = "CUSTOMER_SUPPLIED"
    CUSTOMER_NOMINATED_SUPPLIER = "CUSTOMER_NOMINATED_SUPPLIER"
    UNDECIDED = "UNDECIDED"


OUTSOLE_LABELS: dict[OutsoleSourceType, str] = {
    OutsoleSourceType.OWN_MOLD: "自己开模",
    OutsoleSourceType.CUSTOMER_SUPPLIED: "客供",
    OutsoleSourceType.CUSTOMER_NOMINATED_SUPPLIER: "客户指定供应商",
    OutsoleSourceType.UNDECIDED: "未确定",
}


class InstructionVersion(Base, UUIDPrimaryKey):
    """Immutable snapshot of instruction sheet business content.

    Once created, a version row is NEVER updated or deleted.
    Every edit creates a new version number.
    """

    __tablename__ = "instruction_versions"

    instruction_sheet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("instruction_sheets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    version_origin: Mapped[VersionOrigin] = mapped_column(
        SAEnum(
            VersionOrigin,
            name="version_origin",
            native_enum=False,
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=False,
        default=VersionOrigin.MANUAL,
        index=True,
    )
    based_on_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("instruction_versions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Customer snapshot (immutable — frozen at creation time)
    customer_code_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_style_no_snapshot: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    internal_style_no_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)

    # Product info
    product_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    product_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    season: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    color_description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    size_system: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    sample_purpose: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Requirements
    upper_requirements: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    lining_requirements: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    bottom_requirements: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    workmanship_requirements: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    packaging_requirements: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    other_requirements: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)

    # Outsole
    outsole_source_type: Mapped[Optional[OutsoleSourceType]] = mapped_column(
        SAEnum(
            OutsoleSourceType,
            name="outsole_source_type",
            native_enum=False,
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=True,
    )
    outsole_supplier_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    outsole_mold_notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Customer original material notes (from AI or manual review)
    customer_material_notes: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)

    # Creator
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationships
    instruction_sheet = relationship("InstructionSheet", lazy="selectin", foreign_keys=[instruction_sheet_id])

    # Display helpers
    @property
    def display_style_no(self) -> str:
        return self.customer_style_no_snapshot or self.internal_style_no_snapshot

    def __repr__(self) -> str:
        return (
            f"<InstructionVersion(id={self.id}, sheet={self.instruction_sheet_id}, "
            f"v{self.version_number})>"
        )
