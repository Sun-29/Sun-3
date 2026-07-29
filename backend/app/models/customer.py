"""Customer model."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKey


class Customer(Base, UUIDPrimaryKey, TimestampMixin):
    """Customer (客户资料) — represents a brand or buyer."""

    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_customer_code", "customer_code", unique=True),
        Index("ix_customers_owner_user_id", "owner_user_id"),
        Index("ix_customers_is_active", "is_active"),
        Index("ix_customers_name", "name"),
    )

    customer_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    short_name: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    country_region: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    contact_name: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    contact_email: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
    )
    contact_phone: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    communication_notes: Mapped[Optional[str]] = mapped_column(
        String(2000),
        nullable=True,
    )
    owner_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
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
    )

    # Relationships
    development_items = relationship(
        "DevelopmentItem",
        back_populates="customer",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Customer(id={self.id}, code={self.customer_code}, name={self.name})>"
