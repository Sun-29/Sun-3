"""Instruction material requirement model."""

import enum
import uuid
from typing import Optional

from sqlalchemy import Boolean, Enum as SAEnum, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import UUIDPrimaryKey


class MaterialCategory(str, enum.Enum):
    UPPER = "UPPER"
    LINING = "LINING"
    INSOLE = "INSOLE"
    OUTSOLE = "OUTSOLE"
    HEEL = "HEEL"
    HARDWARE = "HARDWARE"
    ACCESSORY = "ACCESSORY"
    PACKAGING = "PACKAGING"
    OTHER = "OTHER"


CATEGORY_LABELS: dict[MaterialCategory, str] = {
    MaterialCategory.UPPER: "面部",
    MaterialCategory.LINING: "内里",
    MaterialCategory.INSOLE: "内底",
    MaterialCategory.OUTSOLE: "大底",
    MaterialCategory.HEEL: "后跟",
    MaterialCategory.HARDWARE: "五金",
    MaterialCategory.ACCESSORY: "辅料",
    MaterialCategory.PACKAGING: "包装",
    MaterialCategory.OTHER: "其他",
}


class SupplierSource(str, enum.Enum):
    CUSTOMER_SUPPLIED = "CUSTOMER_SUPPLIED"
    CUSTOMER_NOMINATED = "CUSTOMER_NOMINATED"
    SELF_PURCHASE = "SELF_PURCHASE"
    UNDECIDED = "UNDECIDED"


SUPPLIER_SOURCE_LABELS: dict[SupplierSource, str] = {
    SupplierSource.CUSTOMER_SUPPLIED: "客供",
    SupplierSource.CUSTOMER_NOMINATED: "客户指定供应商",
    SupplierSource.SELF_PURCHASE: "自行采购",
    SupplierSource.UNDECIDED: "未确定",
}


class InstructionMaterialRequirement(Base, UUIDPrimaryKey):
    """Material requirements on an instruction sheet — NOT a purchase order.

    Hardware (五金) can have separate rows per color (e.g., gold buckle, silver buckle).
    """

    __tablename__ = "instruction_material_requirements"

    instruction_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("instruction_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    material_category: Mapped[MaterialCategory] = mapped_column(
        SAEnum(
            MaterialCategory,
            name="material_category",
            native_enum=False,
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=False,
        index=True,
    )
    material_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    color: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    specification: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    supplier_source: Mapped[SupplierSource] = mapped_column(
        SAEnum(
            SupplierSource,
            name="supplier_source",
            native_enum=False,
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=False,
        default=SupplierSource.UNDECIDED,
        index=True,
    )
    supplier_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    estimated_usage: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    required_quantity: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    customer_supplied: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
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
            f"<MaterialReq(id={self.id}, cat={self.material_category}, "
            f"name={self.material_name})>"
        )
