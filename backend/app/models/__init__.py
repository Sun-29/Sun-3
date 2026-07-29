"""All database models."""

from app.models.audit_log import AuditLog
from app.models.base import TimestampMixin, UUIDPrimaryKey, utcnow
from app.models.customer import Customer
from app.models.department_task import (
    DEPARTMENT_LABELS,
    Department,
    DepartmentTask,
    DependencyType,
    MaterialReadiness,
    ProgressEventType,
    TaskDependency,
    TaskGroup,
    TaskGroupStatus,
    TaskProgressEvent,
    TaskStatus,
    TASK_STATUS_LABELS,
)
from app.models.development_item import STATUS_LABELS, DevelopmentItem, DevelopmentStatus
from app.models.development_source import DevelopmentSource, SourceType
from app.models.instruction_material_requirement import (
    CATEGORY_LABELS,
    SUPPLIER_SOURCE_LABELS,
    InstructionMaterialRequirement,
    MaterialCategory,
    SupplierSource,
)
from app.models.instruction_review_record import (
    ACTION_LABELS,
    InstructionReviewRecord,
    ReviewAction,
)
from app.models.instruction_sheet import STATUS_LABELS_IS, InstructionSheet, InstructionStatus
from app.models.instruction_size_allocation import InstructionSizeAllocation
from app.models.instruction_version import (
    OUTSOLE_LABELS,
    InstructionVersion,
    OutsoleSourceType,
    VersionOrigin,
)
from app.models.material import (
    DemandStatus,
    Material,
    MaterialDemand,
    MaterialDemandBatch,
    MaterialOrder,
    MaterialOrderItem,
)
from app.models.material_arrival import (
    MaterialArrival,
    MaterialArrivalBatch,
    OutsoleArrival,
    OutsoleCase,
    OutsoleMold,
)
from app.models.refresh_token import RefreshToken
from app.models.supplier import Supplier, SupplierType
from app.models.user import ROLE_LABELS, User, UserRole

__all__ = [
    "ACTION_LABELS",
    "AuditLog",
    "CATEGORY_LABELS",
    "Customer",
    "DemandStatus",
    "DevelopmentItem",
    "DevelopmentSource",
    "DevelopmentStatus",
    "InstructionMaterialRequirement",
    "InstructionReviewRecord",
    "InstructionSheet",
    "InstructionSizeAllocation",
    "InstructionStatus",
    "InstructionVersion",
    "Material",
    "MaterialArrival",
    "MaterialArrivalBatch",
    "MaterialCategory",
    "MaterialDemand",
    "MaterialDemandBatch",
    "MaterialOrder",
    "MaterialOrderItem",
    "OUTSOLE_LABELS",
    "OutsoleArrival",
    "OutsoleCase",
    "OutsoleMold",
    "OutsoleSourceType",
    "RefreshToken",
    "ReviewAction",
    "ROLE_LABELS",
    "SourceType",
    "STATUS_LABELS",
    "STATUS_LABELS_IS",
    "SUPPLIER_SOURCE_LABELS",
    "Supplier",
    "SupplierSource",
    "SupplierType",
    "TimestampMixin",
    "UUIDPrimaryKey",
    "User",
    "UserRole",
    "utcnow",
    "VersionOrigin",
]
