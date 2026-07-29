"""Customer management API endpoints."""

import math
import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import (
    get_current_active_user,
)
from app.db.session import get_db
from app.models.customer import Customer
from app.models.user import User, UserRole
from app.schemas.customer import (
    CustomerCreateRequest,
    CustomerListResponse,
    CustomerUpdateRequest,
)
from app.services.customer import CustomerService

router = APIRouter(tags=["customers"])

# Roles that can view sensitive contact fields
SENSITIVE_ROLES = {UserRole.ADMIN, UserRole.MANAGEMENT, UserRole.BUSINESS}

# Roles that can create/modify customers
CAN_CREATE_ROLES = {UserRole.ADMIN, UserRole.BUSINESS}
CAN_MODIFY_ROLES = {UserRole.ADMIN, UserRole.BUSINESS}


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("User-Agent")


def _include_sensitive(user: User) -> bool:
    """Check if the user can see sensitive contact fields."""
    return user.role in SENSITIVE_ROLES


def _can_create(user: User) -> bool:
    return user.role in CAN_CREATE_ROLES


def _can_modify(user: User, customer: Customer) -> bool:
    """Check if the user can modify a customer."""
    if user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.BUSINESS:
        # BUSINESS can only modify customers they own
        return customer.owner_user_id == user.id
    return False


@router.get("/customers")
async def list_customers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str | None = Query(None),
    country_region: str | None = Query(None),
    owner_user_id: str | None = Query(None),
    is_active: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List customers with pagination and filtering.

    All roles can view the customer list. Contact fields are hidden for production roles.
    """
    customers, total = await CustomerService.list_customers(
        db,
        page=page,
        page_size=page_size,
        keyword=keyword,
        country_region=country_region,
        owner_user_id=owner_user_id,
        is_active=is_active,
    )

    show_sensitive = _include_sensitive(current_user)

    items = []
    for c in customers:
        # Resolve owner display name
        owner_name = None
        if c.owner_user_id:
            owner_result = await db.execute(
                select(User.display_name).where(User.id == c.owner_user_id)
            )
            owner_name = owner_result.scalar_one_or_none()

        resp = CustomerService.customer_to_response(
            c,
            include_sensitive=show_sensitive,
            owner_display_name=owner_name,
        )
        items.append(resp)

    return CustomerListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/customers/{customer_id}")
async def get_customer(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get a single customer's details."""
    customer = await CustomerService.get_customer_by_id(db, customer_id)

    show_sensitive = _include_sensitive(current_user)

    owner_name = None
    if customer.owner_user_id:
        owner_result = await db.execute(
            select(User.display_name).where(User.id == customer.owner_user_id)
        )
        owner_name = owner_result.scalar_one_or_none()

    resp = CustomerService.customer_to_response(
        customer,
        include_sensitive=show_sensitive,
        owner_display_name=owner_name,
    )
    return resp


@router.post("/customers", status_code=201)
async def create_customer(
    body: CustomerCreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Create a new customer (ADMIN, BUSINESS)."""
    if not _can_create(current_user):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "您没有创建客户的权限",
                "details": None,
            },
        )

    owner_uuid = None
    if current_user.role == UserRole.BUSINESS:
        owner_uuid = current_user.id
    elif body.owner_user_id:
        try:
            owner_uuid = uuid.UUID(body.owner_user_id)
        except ValueError:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "无效的负责人ID",
                    "details": None,
                },
            )

    customer = await CustomerService.create_customer(
        db,
        customer_code=body.customer_code,
        name=body.name,
        short_name=body.short_name,
        country_region=body.country_region,
        contact_name=body.contact_name,
        contact_email=body.contact_email,
        contact_phone=body.contact_phone,
        communication_notes=body.communication_notes,
        owner_user_id=owner_uuid,
        is_active=body.is_active,
        created_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    owner_name = None
    if customer.owner_user_id:
        owner_result = await db.execute(
            select(User.display_name).where(User.id == customer.owner_user_id)
        )
        owner_name = owner_result.scalar_one_or_none()

    return CustomerService.customer_to_response(
        customer,
        include_sensitive=True,
        owner_display_name=owner_name,
    )


@router.patch("/customers/{customer_id}")
async def update_customer(
    customer_id: uuid.UUID,
    body: CustomerUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Update a customer's profile."""
    customer = await CustomerService.get_customer_by_id(db, customer_id)

    if not _can_modify(current_user, customer):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "您没有修改该客户的权限",
                "details": None,
            },
        )

    owner_uuid = None
    if body.owner_user_id is not None:
        if current_user.role == UserRole.BUSINESS and body.owner_user_id != str(current_user.id):
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "AUTH_PERMISSION_DENIED",
                    "message": "业务人员不能将客户转交给其他负责人",
                    "details": None,
                },
            )
        try:
            owner_uuid = uuid.UUID(body.owner_user_id) if body.owner_user_id else None
        except ValueError:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "无效的负责人ID",
                    "details": None,
                },
            )

    updated = await CustomerService.update_customer(
        db,
        customer,
        name=body.name,
        short_name=body.short_name,
        country_region=body.country_region,
        contact_name=body.contact_name,
        contact_email=body.contact_email,
        contact_phone=body.contact_phone,
        communication_notes=body.communication_notes,
        owner_user_id=owner_uuid,
        fields_set=body.model_fields_set,
        updated_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    owner_name = None
    if updated.owner_user_id:
        owner_result = await db.execute(
            select(User.display_name).where(User.id == updated.owner_user_id)
        )
        owner_name = owner_result.scalar_one_or_none()

    return CustomerService.customer_to_response(
        updated,
        include_sensitive=True,
        owner_display_name=owner_name,
    )


@router.post("/customers/{customer_id}/deactivate")
async def deactivate_customer(
    customer_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Deactivate a customer (ADMIN only)."""
    if current_user.role != UserRole.ADMIN:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "只有系统管理员可以停用客户",
                "details": None,
            },
        )

    customer = await CustomerService.get_customer_by_id(db, customer_id)
    await CustomerService.set_active(
        db,
        customer,
        is_active=False,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "客户已停用"}


@router.post("/customers/{customer_id}/activate")
async def activate_customer(
    customer_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Activate a customer (ADMIN only)."""
    if current_user.role != UserRole.ADMIN:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "只有系统管理员可以启用客户",
                "details": None,
            },
        )

    customer = await CustomerService.get_customer_by_id(db, customer_id)
    await CustomerService.set_active(
        db,
        customer,
        is_active=True,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "客户已启用"}
