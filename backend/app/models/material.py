"""Material catalog model."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKey
from app.models.instruction_material_requirement import MaterialCategory, SupplierSource


class Material(Base, UUIDPrimaryKey, TimestampMixin):
    __tablename__ = "materials"

    material_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    material_category: Mapped[MaterialCategory] = mapped_column(
        SAEnum(MaterialCategory, name="material_category", native_enum=False, validate_strings=True, create_constraint=True),
        nullable=False, index=True,
    )
    default_unit: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    default_supplier_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True)
    specification: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# ============ Material Demand ============

class DemandStatus(str, enum.Enum):
    NOT_ORDERED = "NOT_ORDERED"
    ORDERED = "ORDERED"
    PARTIAL = "PARTIAL"
    READY = "READY"
    NOT_REQUIRED = "NOT_REQUIRED"
    CANCELLED = "CANCELLED"


class MaterialDemandBatch(Base, UUIDPrimaryKey):
    __tablename__ = "material_demand_batches"

    instruction_sheet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("instruction_sheets.id", ondelete="RESTRICT"), nullable=False, index=True)
    instruction_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("instruction_versions.id", ondelete="RESTRICT"), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    generated_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    superseded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_by_batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("material_demand_batches.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)


class MaterialDemand(Base, UUIDPrimaryKey, TimestampMixin):
    __tablename__ = "material_demands"

    demand_batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("material_demand_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    source_requirement_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("instruction_material_requirements.id", ondelete="SET NULL"), nullable=True)
    material_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("materials.id", ondelete="SET NULL"), nullable=True)
    material_category: Mapped[MaterialCategory] = mapped_column(SAEnum(MaterialCategory, name="material_category", native_enum=False, validate_strings=True, create_constraint=True), nullable=False)
    material_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    color_snapshot: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    specification_snapshot: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    supplier_source: Mapped[SupplierSource] = mapped_column(SAEnum(SupplierSource, name="supplier_source", native_enum=False, validate_strings=True, create_constraint=True), nullable=False)
    nominated_supplier_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    supplier_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    required_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="NOT_ORDERED", index=True)
    notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# ============ Material Order ============

class MaterialOrder(Base, UUIDPrimaryKey, TimestampMixin):
    __tablename__ = "material_orders"

    order_no: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    supplier_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT", index=True)
    expected_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    placed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class MaterialOrderItem(Base, UUIDPrimaryKey):
    __tablename__ = "material_order_items"

    material_order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("material_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    material_demand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("material_demands.id", ondelete="RESTRICT"), nullable=False, index=True)
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    unit: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
