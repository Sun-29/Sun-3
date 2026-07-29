"""Department task models for cutting, upper, and bottom departments."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKey, utcnow


class Department(str, enum.Enum):
    CUTTING = "CUTTING"
    UPPER = "UPPER"
    BOTTOM = "BOTTOM"


DEPARTMENT_LABELS: dict[Department, str] = {
    Department.CUTTING: "裁断",
    Department.UPPER: "面部",
    Department.BOTTOM: "底部",
}


class TaskGroupStatus(str, enum.Enum):
    PLANNED = "PLANNED"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    OUTDATED = "OUTDATED"
    CANCELLED = "CANCELLED"


class TaskStatus(str, enum.Enum):
    PLANNED = "PLANNED"
    WAITING_MATERIAL = "WAITING_MATERIAL"
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


TASK_STATUS_LABELS: dict[TaskStatus, str] = {
    TaskStatus.PLANNED: "已计划",
    TaskStatus.WAITING_MATERIAL: "等待材料",
    TaskStatus.READY: "可开始",
    TaskStatus.IN_PROGRESS: "进行中",
    TaskStatus.PAUSED: "已暂停",
    TaskStatus.COMPLETED: "已完成",
    TaskStatus.CANCELLED: "已取消",
}


class MaterialReadiness(str, enum.Enum):
    UNKNOWN = "UNKNOWN"
    NOT_READY = "NOT_READY"
    PARTIAL = "PARTIAL"
    READY = "READY"


class DependencyType(str, enum.Enum):
    PROCESS = "PROCESS"
    MATERIAL = "MATERIAL"
    OUTSOLE = "OUTSOLE"


class ProgressEventType(str, enum.Enum):
    CREATED = "CREATED"
    READINESS_REFRESHED = "READINESS_REFRESHED"
    STARTED = "STARTED"
    PROGRESS_UPDATED = "PROGRESS_UPDATED"
    PAUSED = "PAUSED"
    RESUMED = "RESUMED"
    COMPLETED = "COMPLETED"
    REOPENED = "REOPENED"
    CANCELLED = "CANCELLED"


# ======== Task Group ========

class TaskGroup(Base, UUIDPrimaryKey, TimestampMixin):
    __tablename__ = "task_groups"

    instruction_sheet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("instruction_sheets.id", ondelete="RESTRICT"), nullable=False, index=True)
    instruction_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("instruction_versions.id", ondelete="RESTRICT"), nullable=False, unique=True)
    development_item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("development_items.id", ondelete="SET NULL"), nullable=True)
    customer_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    material_demand_batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("material_demand_batches.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PLANNED", index=True)
    revision_warning: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generated_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    activated_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cancel_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)


# ======== Department Task ========

class DepartmentTask(Base, UUIDPrimaryKey, TimestampMixin):
    __tablename__ = "department_tasks"
    __table_args__ = (UniqueConstraint("task_group_id", "department"),)

    task_group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("task_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    department: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    task_name: Mapped[str] = mapped_column(String(200), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PLANNED", index=True)
    assigned_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    planned_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    material_readiness_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNKNOWN")
    material_readiness_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    planned_start_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    planned_finish_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_start_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_finish_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    pause_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


# ======== Task Dependency ========

class TaskDependency(Base, UUIDPrimaryKey):
    __tablename__ = "task_dependencies"

    predecessor_task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("department_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    successor_task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("department_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    dependency_type: Mapped[str] = mapped_column(String(20), nullable=False, default="PROCESS")
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ======== Task Progress Event ========

class TaskProgressEvent(Base, UUIDPrimaryKey):
    __tablename__ = "task_progress_events"

    department_task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("department_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    to_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    previous_completed_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_completed_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    actor_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
