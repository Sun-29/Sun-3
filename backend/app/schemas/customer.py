"""Customer management schemas."""

from typing import Optional

from pydantic import BaseModel, Field


class CustomerCreateRequest(BaseModel):
    customer_code: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=200)
    short_name: Optional[str] = Field(None, max_length=100)
    country_region: Optional[str] = Field(None, max_length=100)
    contact_name: Optional[str] = Field(None, max_length=100)
    contact_email: Optional[str] = Field(None, max_length=200)
    contact_phone: Optional[str] = Field(None, max_length=50)
    communication_notes: Optional[str] = Field(None, max_length=2000)
    owner_user_id: Optional[str] = None
    is_active: bool = True


class CustomerUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    short_name: Optional[str] = Field(None, max_length=100)
    country_region: Optional[str] = Field(None, max_length=100)
    contact_name: Optional[str] = Field(None, max_length=100)
    contact_email: Optional[str] = Field(None, max_length=200)
    contact_phone: Optional[str] = Field(None, max_length=50)
    communication_notes: Optional[str] = Field(None, max_length=2000)
    owner_user_id: Optional[str] = None


class CustomerResponse(BaseModel):
    """Full customer response — sensitive contact fields included.

    Only returned to ADMIN, MANAGEMENT, BUSINESS roles.
    """

    id: str
    customer_code: str
    name: str
    short_name: Optional[str] = None
    country_region: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    communication_notes: Optional[str] = None
    owner_user_id: Optional[str] = None
    owner_display_name: Optional[str] = None
    is_active: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = {"from_attributes": True}


class CustomerBriefResponse(BaseModel):
    """Limited customer response — no contact fields.

    Returned to MATERIAL, CUTTING, UPPER, BOTTOM roles.
    """

    id: str
    customer_code: str
    name: str
    short_name: Optional[str] = None
    country_region: Optional[str] = None
    is_active: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = {"from_attributes": True}


class CustomerListResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    total_pages: int
