"""Instruction sheet schemas."""

from typing import Optional

from pydantic import BaseModel, Field

from app.models.instruction_material_requirement import MaterialCategory, SupplierSource
from app.models.instruction_version import OutsoleSourceType


# ============ Instruction Sheet ============


class InstructionSheetBrief(BaseModel):
    """Brief response for list views."""

    id: str
    instruction_no: str
    development_item_id: str
    customer_id: str
    customer_name: Optional[str] = None
    customer_code: Optional[str] = None
    display_style_no: str
    owner_user_id: Optional[str] = None
    owner_display_name: Optional[str] = None
    status: str
    status_label: str
    current_version_number: Optional[int] = None
    confirmed_version_number: Optional[int] = None
    total_quantity: Optional[int] = None
    version_origin: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = {"from_attributes": True}


class InstructionSheetListResponse(BaseModel):
    items: list[InstructionSheetBrief]
    total: int
    page: int
    page_size: int
    total_pages: int


# ============ Size Allocation ============


class SizeAllocationInput(BaseModel):
    size_label: str = Field(..., min_length=1, max_length=20)
    quantity: int = Field(..., gt=0)
    sort_order: int = 0


class SizeAllocationResponse(BaseModel):
    id: str
    size_label: str
    quantity: int
    sort_order: int

    model_config = {"from_attributes": True}


# ============ Material Requirement ============


class MaterialRequirementInput(BaseModel):
    material_category: MaterialCategory
    material_name: str = Field(..., min_length=1, max_length=200)
    color: Optional[str] = Field(None, max_length=100)
    specification: Optional[str] = Field(None, max_length=500)
    supplier_source: SupplierSource = SupplierSource.UNDECIDED
    supplier_name: Optional[str] = Field(None, max_length=200)
    unit: Optional[str] = Field(None, max_length=20)
    estimated_usage: Optional[float] = Field(None, ge=0)
    required_quantity: Optional[float] = Field(None, ge=0)
    customer_supplied: bool = False
    notes: Optional[str] = Field(None, max_length=1000)
    sort_order: int = 0


class MaterialRequirementResponse(BaseModel):
    id: str
    material_category: str
    material_category_label: str
    material_name: str
    color: Optional[str] = None
    specification: Optional[str] = None
    supplier_source: str
    supplier_source_label: str
    supplier_name: Optional[str] = None
    unit: Optional[str] = None
    estimated_usage: Optional[float] = None
    required_quantity: Optional[float] = None
    customer_supplied: bool = False
    notes: Optional[str] = None
    sort_order: int = 0

    model_config = {"from_attributes": True}


# ============ Version ============


class VersionCreateRequest(BaseModel):
    """Create a new version of an instruction sheet.

    Contains the complete business content for the new version,
    including size allocations and material requirements.
    """

    product_name: Optional[str] = Field(None, max_length=200)
    product_category: Optional[str] = Field(None, max_length=100)
    season: Optional[str] = Field(None, max_length=100)
    color_description: Optional[str] = Field(None, max_length=500)
    total_quantity: int = Field(..., gt=0)
    size_system: Optional[str] = Field(None, max_length=50)
    sample_purpose: Optional[str] = Field(None, max_length=500)

    # Requirements
    upper_requirements: Optional[str] = Field(None, max_length=2000)
    lining_requirements: Optional[str] = Field(None, max_length=2000)
    bottom_requirements: Optional[str] = Field(None, max_length=2000)
    workmanship_requirements: Optional[str] = Field(None, max_length=2000)
    packaging_requirements: Optional[str] = Field(None, max_length=2000)
    other_requirements: Optional[str] = Field(None, max_length=2000)

    # Outsole
    outsole_source_type: Optional[OutsoleSourceType] = None
    outsole_supplier_name: Optional[str] = Field(None, max_length=200)
    outsole_mold_notes: Optional[str] = Field(None, max_length=1000)

    # Customer material notes
    customer_material_notes: Optional[str] = Field(None, max_length=2000)

    # Size and material allocations
    sizes: list[SizeAllocationInput] = []
    materials: list[MaterialRequirementInput] = []


class VersionResponse(BaseModel):
    id: str
    instruction_sheet_id: str
    version_number: int
    version_origin: str
    based_on_version_id: Optional[str] = None
    based_on_version_number: Optional[int] = None

    # Customer snapshots
    customer_code_snapshot: str
    customer_name_snapshot: str
    customer_style_no_snapshot: Optional[str] = None
    internal_style_no_snapshot: str
    display_style_no: str

    # Product info
    product_name: Optional[str] = None
    product_category: Optional[str] = None
    season: Optional[str] = None
    color_description: Optional[str] = None
    total_quantity: int
    size_system: Optional[str] = None
    sample_purpose: Optional[str] = None

    # Requirements
    upper_requirements: Optional[str] = None
    lining_requirements: Optional[str] = None
    bottom_requirements: Optional[str] = None
    workmanship_requirements: Optional[str] = None
    packaging_requirements: Optional[str] = None
    other_requirements: Optional[str] = None

    # Outsole
    outsole_source_type: Optional[str] = None
    outsole_source_label: Optional[str] = None
    outsole_supplier_name: Optional[str] = None
    outsole_mold_notes: Optional[str] = None

    # Customer material notes
    customer_material_notes: Optional[str] = None

    created_by: Optional[str] = None
    created_by_name: Optional[str] = None
    created_at: Optional[str] = None

    # Nested
    sizes: list[SizeAllocationResponse] = []
    materials: list[MaterialRequirementResponse] = []
    total_size_quantity: int = 0

    model_config = {"from_attributes": True}


class VersionListResponse(BaseModel):
    items: list[VersionResponse]
    total: int


# ============ Review Record ============


class ReviewRecordResponse(BaseModel):
    id: str
    instruction_sheet_id: str
    instruction_version_id: Optional[str] = None
    version_number: Optional[int] = None
    action: str
    action_label: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    comment: Optional[str] = None
    actor_user_id: Optional[str] = None
    actor_display_name: Optional[str] = None
    created_at: Optional[str] = None

    model_config = {"from_attributes": True}


class ReviewRecordListResponse(BaseModel):
    items: list[ReviewRecordResponse]
    total: int


# ============ Workflow Actions ============


class RejectRequest(BaseModel):
    comment: str = Field(..., min_length=1, max_length=1000)


# ============ Version Comparison ============


class CompareFieldChange(BaseModel):
    field: str
    label: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None


class CompareResult(BaseModel):
    from_version_id: str
    from_version_number: int
    to_version_id: str
    to_version_number: int
    changed_fields: list[CompareFieldChange]
    sizes_added: list[SizeAllocationResponse]
    sizes_removed: list[SizeAllocationResponse]
    sizes_changed: list[dict]
    materials_added: list[MaterialRequirementResponse]
    materials_removed: list[MaterialRequirementResponse]
    materials_changed: list[dict]
