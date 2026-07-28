"""User management API endpoints (ADMIN only)."""

import math
import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import require_admin
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.user import (
    UserCreateRequest,
    UserListResponse,
    UserResetPasswordRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services.user import UserService

router = APIRouter(tags=["users"])


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("User-Agent")


@router.get("/users", response_model=UserListResponse)
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    username: str | None = Query(None),
    display_name: str | None = Query(None),
    role: UserRole | None = Query(None),
    is_active: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> UserListResponse:
    """List users (ADMIN only)."""
    users, total = await UserService.list_users(
        db,
        page=page,
        page_size=page_size,
        username=username,
        display_name=display_name,
        role=role,
        is_active=is_active,
    )
    return UserListResponse(
        items=[UserResponse(**UserService.user_to_response(u)) for u in users],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> UserResponse:
    """Get a single user's details (ADMIN only)."""
    user = await UserService.get_user_by_id(db, user_id)
    return UserResponse(**UserService.user_to_response(user))


@router.post("/users", response_model=UserResponse, status_code=201)
async def create_user(
    body: UserCreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> UserResponse:
    """Create a new user (ADMIN only)."""
    user = await UserService.create_user(
        db,
        username=body.username,
        display_name=body.display_name,
        role=body.role,
        password=body.initial_password,
        is_active=body.is_active,
        created_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return UserResponse(**UserService.user_to_response(user))


@router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: uuid.UUID,
    body: UserUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> UserResponse:
    """Update a user profile (ADMIN only).

    - Cannot deactivate self
    - Cannot deactivate or demote the last active ADMIN
    """
    target = await UserService.get_user_by_id(db, user_id)

    # Prevent self-deactivation
    if body.is_active is False and target.id == current_user.id:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "LAST_ADMIN_PROTECTED",
                "message": "不能停用自己的账户",
                "details": None,
            },
        )

    # Prevent removing last active ADMIN
    if (
        (body.is_active is False or body.role is not None and body.role != UserRole.ADMIN)
        and target.role == UserRole.ADMIN
        and target.is_active
    ):
        from sqlalchemy import func, select
        # Serialize changes that could remove the final active administrator.
        # The transaction-scoped advisory lock prevents concurrent requests
        # from both observing the same pre-change administrator count.
        await db.execute(select(func.pg_advisory_xact_lock(739_029_003)))
        count_result = await db.execute(
            select(func.count())
            .select_from(User)
            .where(User.role == UserRole.ADMIN)
            .where(User.is_active.is_(True))
            .where(User.deleted_at.is_(None))
        )
        admin_count = count_result.scalar() or 0
        if admin_count <= 1:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "LAST_ADMIN_PROTECTED",
                    "message": "不能停用或降级系统中最后一个启用的系统管理员",
                    "details": None,
                },
            )

    updated = await UserService.update_user(
        db,
        target,
        display_name=body.display_name,
        role=body.role,
        is_active=body.is_active,
        updated_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return UserResponse(**UserService.user_to_response(updated))


@router.post("/users/{user_id}/reset-password")
async def reset_user_password(
    user_id: uuid.UUID,
    body: UserResetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict:
    """Reset a user's password (ADMIN only)."""
    target = await UserService.get_user_by_id(db, user_id)
    await UserService.reset_password(
        db,
        target,
        new_password=body.new_password,
        reset_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "密码重置成功"}
