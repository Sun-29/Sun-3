"""Development item and source schemas."""

from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.models.development_item import DevelopmentStatus
from app.models.development_source import SourceType


# ============ Development Item ============


class DevelopmentCreateRequest(BaseModel):
    customer_id: str = Field(..., min_length=1)
    customer_style_no: Optional[str] = Field(None, max_length=128)
    internal_style_no: str = Field(..., min_length=1, max_length=128)
    product_name: Optional[str] = Field(None, max_length=200)
    product_category: Optional[str] = Field(None, max_length=100)
    season: Optional[str] = Field(None, max_length=100)
    color_description: Optional[str] = Field(None, max_length=500)
    sample_quantity: int = Field(1, ge=1)
    requirements_summary: Optional[str] = Field(None, max_length=2000)
    source_received_at: Optional[str] = None
    target_date: Optional[str] = None
    owner_user_id: Optional[str] = None


class DevelopmentUpdateRequest(BaseModel):
    customer_style_no: Optional[str] = Field(None, max_length=128)
    internal_style_no: Optional[str] = Field(None, max_length=128)
    product_name: Optional[str] = Field(None, max_length=200)
    product_category: Optional[str] = Field(None, max_length=100)
    season: Optional[str] = Field(None, max_length=100)
    color_description: Optional[str] = Field(None, max_length=500)
    sample_quantity: Optional[int] = Field(None, ge=1)
    requirements_summary: Optional[str] = Field(None, max_length=2000)
    source_received_at: Optional[str] = None
    target_date: Optional[str] = None
    owner_user_id: Optional[str] = None
    blocked_reason: Optional[str] = Field(None, max_length=500)


class DevelopmentStatusRequest(BaseModel):
    status: DevelopmentStatus = Field(...)
    blocked_reason: Optional[str] = Field(None, max_length=500)


class DevelopmentItemResponse(BaseModel):
    id: str
    customer_id: str
    customer_name: Optional[str] = None
    customer_code: Optional[str] = None
    customer_style_no: Optional[str] = None
    internal_style_no: str
    display_style_no: str
    product_name: Optional[str] = None
    product_category: Optional[str] = None
    season: Optional[str] = None
    color_description: Optional[str] = None
    sample_quantity: int = 1
    requirements_summary: Optional[str] = None
    source_received_at: Optional[str] = None
    target_date: Optional[str] = None
    owner_user_id: Optional[str] = None
    owner_display_name: Optional[str] = None
    status: str
    status_label: str
    blocked_reason: Optional[str] = None
    is_blocked: bool = False
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = {"from_attributes": True}


class DevelopmentListResponse(BaseModel):
    items: list[DevelopmentItemResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ============ Development Source ============


class SourceCreateRequest(BaseModel):
    source_type: SourceType
    original_filename: Optional[str] = Field(None, max_length=255)
    storage_path: Optional[str] = Field(None, max_length=500)
    external_reference: Optional[str] = Field(None, max_length=500)
    mime_type: Optional[str] = Field(None, max_length=100)
    file_size: Optional[int] = Field(None, ge=0)
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("storage_path")
    @classmethod
    def validate_storage_path(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        # Reject path traversal attempts
        if ".." in v:
            raise ValueError("storage_path must not contain '..'")
        # Reject absolute paths
        if v.startswith("/") or (len(v) >= 2 and v[1] == ":"):
            raise ValueError("storage_path must be relative, not absolute")
        return v


class SourceResponse(BaseModel):
    id: str
    development_item_id: str
    source_type: str
    original_filename: Optional[str] = None
    storage_path: Optional[str] = None
    external_reference: Optional[str] = None
    mime_type: Optional[str] = None
    file_size: Optional[int] = None
    notes: Optional[str] = None
    uploaded_by: Optional[str] = None
    created_at: Optional[str] = None

    model_config = {"from_attributes": True}


class SourceListResponse(BaseModel):
    items: list[SourceResponse]
    total: int
