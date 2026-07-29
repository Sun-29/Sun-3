"""Development item and source API endpoints."""

import math
import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import get_current_active_user
from app.db.session import get_db
from app.models.development_item import DevelopmentItem, DevelopmentStatus
from app.models.user import User, UserRole
from app.schemas.development import (
    DevelopmentCreateRequest,
    DevelopmentItemResponse,
    DevelopmentListResponse,
    DevelopmentStatusRequest,
    DevelopmentUpdateRequest,
    SourceCreateRequest,
    SourceListResponse,
    SourceResponse,
)
from app.services.development import DevelopmentService

router = APIRouter(tags=["development"])
BUSINESS_TIMEZONE = timezone(timedelta(hours=8))  # Asia/Shanghai

# Roles that can create/modify development items
CAN_CREATE_ROLES = {UserRole.ADMIN, UserRole.BUSINESS}

# Roles that can modify (ADMIN: all, BUSINESS: own)
CAN_MODIFY_ROLES = {UserRole.ADMIN, UserRole.BUSINESS}


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("User-Agent")


def _parse_business_datetime(value: str) -> datetime:
    """Parse an ISO timestamp and interpret a naive value in Asia/Shanghai."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=BUSINESS_TIMEZONE)
    return parsed


def _can_create(user: User) -> bool:
    return user.role in CAN_CREATE_ROLES


def _can_modify(user: User, item: DevelopmentItem | None = None) -> bool:
    """Check if user can modify. None item = checking general create permission."""
    if user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.BUSINESS:
        if item is None:
            return True  # Creating
        return item.owner_user_id == user.id
    return False


async def _resolve_owner_name(db: AsyncSession, owner_user_id) -> str | None:
    """Resolve owner display name from user ID."""
    if owner_user_id:
        result = await db.execute(
            select(User.display_name).where(User.id == owner_user_id)
        )
        return result.scalar_one_or_none()
    return None


# ============ Development Items ============


@router.get("/development-items")
async def list_items(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    customer_id: str | None = Query(None),
    owner_user_id: str | None = Query(None),
    status: DevelopmentStatus | None = Query(None),
    keyword: str | None = Query(None),
    target_date_from: str | None = Query(None),
    target_date_to: str | None = Query(None),
    blocked_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List development items with pagination and filtering. All roles can view."""
    items, total = await DevelopmentService.list_items(
        db,
        page=page,
        page_size=page_size,
        customer_id=customer_id,
        owner_user_id=owner_user_id,
        status=status,
        keyword=keyword,
        target_date_from=target_date_from,
        target_date_to=target_date_to,
        blocked_only=blocked_only,
    )

    resp_items = []
    for item in items:
        d = DevelopmentService.item_to_response(item)
        d["owner_display_name"] = await _resolve_owner_name(db, item.owner_user_id)
        resp_items.append(d)

    return DevelopmentListResponse(
        items=[DevelopmentItemResponse(**d) for d in resp_items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/development-items/{item_id}")
async def get_item(
    item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get a single development item's details. All roles can view."""
    item = await DevelopmentService.get_item_by_id(db, item_id)
    d = DevelopmentService.item_to_response(item)
    d["owner_display_name"] = await _resolve_owner_name(db, item.owner_user_id)
    return DevelopmentItemResponse(**d)


@router.post("/development-items", status_code=201)
async def create_item(
    body: DevelopmentCreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Create a new development item (ADMIN, BUSINESS)."""
    if not _can_create(current_user):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "您没有创建开发款的权限",
                "details": None,
            },
        )

    # Parse dates
    source_received_at = None
    if body.source_received_at:
        try:
            source_received_at = _parse_business_datetime(body.source_received_at)
        except ValueError:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "无效的日期格式：source_received_at",
                    "details": None,
                },
            )

    target_date = None
    if body.target_date:
        try:
            target_date = _parse_business_datetime(body.target_date)
        except ValueError:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "无效的日期格式：target_date",
                    "details": None,
                },
            )

    customer_uuid = None
    try:
        customer_uuid = uuid.UUID(body.customer_id)
    except ValueError:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "VALIDATION_ERROR",
                "message": "无效的客户ID",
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

    item = await DevelopmentService.create_item(
        db,
        customer_id=customer_uuid,
        internal_style_no=body.internal_style_no,
        customer_style_no=body.customer_style_no,
        product_name=body.product_name,
        product_category=body.product_category,
        season=body.season,
        color_description=body.color_description,
        sample_quantity=body.sample_quantity,
        requirements_summary=body.requirements_summary,
        source_received_at=source_received_at,
        target_date=target_date,
        owner_user_id=owner_uuid,
        created_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    d = DevelopmentService.item_to_response(item)
    d["owner_display_name"] = await _resolve_owner_name(db, item.owner_user_id)
    return DevelopmentItemResponse(**d)


@router.patch("/development-items/{item_id}")
async def update_item(
    item_id: uuid.UUID,
    body: DevelopmentUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Update a development item's fields. Does NOT change status."""
    item = await DevelopmentService.get_item_by_id(db, item_id)

    if not _can_modify(current_user, item):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "您没有修改该开发款的权限",
                "details": None,
            },
        )

    # Parse dates
    source_received_at = None
    if body.source_received_at is not None:
        try:
            source_received_at = _parse_business_datetime(body.source_received_at) if body.source_received_at else None
        except ValueError:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "无效的日期格式：source_received_at",
                    "details": None,
                },
            )

    target_date = None
    if body.target_date is not None:
        try:
            target_date = _parse_business_datetime(body.target_date) if body.target_date else None
        except ValueError:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "无效的日期格式：target_date",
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
                    "message": "业务人员不能将开发款转交给其他负责人",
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

    updated = await DevelopmentService.update_item(
        db,
        item,
        customer_style_no=body.customer_style_no,
        internal_style_no=body.internal_style_no,
        product_name=body.product_name,
        product_category=body.product_category,
        season=body.season,
        color_description=body.color_description,
        sample_quantity=body.sample_quantity,
        requirements_summary=body.requirements_summary,
        source_received_at=source_received_at,
        target_date=target_date,
        owner_user_id=owner_uuid,
        blocked_reason=body.blocked_reason,
        fields_set=body.model_fields_set,
        updated_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    d = DevelopmentService.item_to_response(updated)
    d["owner_display_name"] = await _resolve_owner_name(db, updated.owner_user_id)
    return DevelopmentItemResponse(**d)


@router.post("/development-items/{item_id}/status")
async def change_item_status(
    item_id: uuid.UUID,
    body: DevelopmentStatusRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Change a development item's status with transition validation.

    ADMIN and BUSINESS can change status.
    BUSINESS can only change status of items they own.
    """
    item = await DevelopmentService.get_item_by_id(db, item_id)

    if not _can_modify(current_user, item):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "您没有变更该开发款状态的权限",
                "details": None,
            },
        )

    updated = await DevelopmentService.change_status(
        db,
        item,
        new_status=body.status,
        blocked_reason=body.blocked_reason,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    d = DevelopmentService.item_to_response(updated)
    d["owner_display_name"] = await _resolve_owner_name(db, updated.owner_user_id)
    return DevelopmentItemResponse(**d)


@router.delete("/development-items/{item_id}")
async def delete_item(
    item_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Soft delete a development item (ADMIN only)."""
    if current_user.role != UserRole.ADMIN:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "只有系统管理员可以删除开发款",
                "details": None,
            },
        )

    item = await DevelopmentService.get_item_by_id(db, item_id)
    await DevelopmentService.soft_delete(
        db,
        item,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "开发款已删除"}


# ============ Development Sources ============


@router.get("/development-items/{item_id}/sources")
async def list_sources(
    item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List all source materials for a development item. All roles can view.

    Source list is available to all authenticated users so production teams
    can reference original materials.
    """
    # Verify the item exists
    await DevelopmentService.get_item_by_id(db, item_id)

    sources = await DevelopmentService.list_sources(db, item_id)
    items = [SourceResponse(**DevelopmentService.source_to_response(s)) for s in sources]
    return SourceListResponse(items=items, total=len(items))


@router.post("/development-items/{item_id}/sources", status_code=201)
async def add_source(
    item_id: uuid.UUID,
    body: SourceCreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Add a source material metadata record (ADMIN, BUSINESS)."""
    item = await DevelopmentService.get_item_by_id(db, item_id)

    # ADMIN can add to any item, BUSINESS only to own items
    if not _can_modify(current_user, item):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "您没有为该开发款添加来源资料的权限",
                "details": None,
            },
        )

    source = await DevelopmentService.add_source(
        db,
        item_id=item_id,
        source_type=body.source_type,
        original_filename=body.original_filename,
        storage_path=body.storage_path,
        external_reference=body.external_reference,
        mime_type=body.mime_type,
        file_size=body.file_size,
        notes=body.notes,
        uploaded_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return SourceResponse(**DevelopmentService.source_to_response(source))


@router.delete("/development-items/{item_id}/sources/{source_id}")
async def delete_source(
    item_id: uuid.UUID,
    source_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Delete a source material metadata record (ADMIN, BUSINESS owner)."""
    item = await DevelopmentService.get_item_by_id(db, item_id)

    if not _can_modify(current_user, item):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "您没有删除该来源资料的权限",
                "details": None,
            },
        )

    source = await DevelopmentService.get_source_by_id(db, item_id, source_id)
    await DevelopmentService.delete_source(
        db,
        source,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "来源资料已删除"}
