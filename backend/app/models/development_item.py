"""Development item model."""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKey


class DevelopmentStatus(str, enum.Enum):
    """Development item status."""

    DRAFT = "DRAFT"
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION"
    READY_FOR_INSTRUCTION = "READY_FOR_INSTRUCTION"
    ON_HOLD = "ON_HOLD"
    CANCELLED = "CANCELLED"


STATUS_LABELS: dict[DevelopmentStatus, str] = {
    DevelopmentStatus.DRAFT: "草稿",
    DevelopmentStatus.PENDING_CONFIRMATION: "等待确认",
    DevelopmentStatus.READY_FOR_INSTRUCTION: "可生成指令单",
    DevelopmentStatus.ON_HOLD: "暂停",
    DevelopmentStatus.CANCELLED: "已取消",
}


class DevelopmentItem(Base, UUIDPrimaryKey, TimestampMixin):
    """Development item (开发款) — a style under development for a customer."""

    __tablename__ = "development_items"
    __table_args__ = (
        Index(
            "uq_development_items_customer_style",
            "customer_id",
            "customer_style_no",
            unique=True,
            postgresql_where=text("customer_style_no IS NOT NULL"),
        ),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_style_no: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
    )
    internal_style_no: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
        index=True,
    )
    product_name: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
    )
    product_category: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    season: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    color_description: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    sample_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )
    requirements_summary: Mapped[Optional[str]] = mapped_column(
        String(2000),
        nullable=True,
    )
    source_received_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    target_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    owner_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[DevelopmentStatus] = mapped_column(
        SAEnum(
            DevelopmentStatus,
            name="development_status",
            native_enum=False,
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=False,
        default=DevelopmentStatus.DRAFT,
        index=True,
    )
    blocked_reason: Mapped[Optional[str]] = mapped_column(
        String(500),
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
    customer = relationship(
        "Customer", back_populates="development_items", lazy="selectin"
    )
    sources = relationship(
        "DevelopmentSource",
        back_populates="development_item",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    @property
    def display_style_no(self) -> str:
        """Computed display style number: prefer customer_style_no over internal_style_no."""
        return self.customer_style_no or self.internal_style_no

    def __repr__(self) -> str:
        return f"<DevelopmentItem(id={self.id}, internal={self.internal_style_no})>"
