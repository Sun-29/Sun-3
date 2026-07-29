"""Development source model — file and reference metadata."""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, Enum as SAEnum, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import UUIDPrimaryKey, utcnow


class SourceType(str, enum.Enum):
    """Type of development source material."""

    EXCEL = "EXCEL"
    PDF = "PDF"
    IMAGE = "IMAGE"
    EMAIL = "EMAIL"
    OTHER = "OTHER"


class DevelopmentSource(Base, UUIDPrimaryKey):
    """Source material metadata linked to a development item.

    Only stores metadata — never binary file content.
    """

    __tablename__ = "development_sources"

    development_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("development_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_type: Mapped[SourceType] = mapped_column(
        SAEnum(
            SourceType,
            name="source_type",
            native_enum=False,
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=False,
        index=True,
    )
    original_filename: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    storage_path: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    external_reference: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    mime_type: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    file_size: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        nullable=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
    )
    uploaded_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    development_item = relationship("DevelopmentItem", back_populates="sources")

    def __repr__(self) -> str:
        return f"<DevelopmentSource(id={self.id}, type={self.source_type})>"
