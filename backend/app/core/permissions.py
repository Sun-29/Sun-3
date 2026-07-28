"""Permission dependencies for FastAPI routes."""

from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import ROLE_LABELS, User, UserRole


async def get_token_from_header(request: Request) -> str:
    """Extract Bearer token from Authorization header."""
    authorization: str = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_TOKEN_INVALID",
                "message": "无效的认证令牌",
                "details": None,
            },
        )
    return authorization.removeprefix("Bearer ").strip()


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Dependency: validate access token and return current user."""
    token = await get_token_from_header(request)

    try:
        payload = decode_access_token(token)
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_TOKEN_EXPIRED",
                "message": "访问令牌已过期或无效",
                "details": str(exc) if __debug__ else None,
            },
        )

    # Validate token type
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_TOKEN_INVALID",
                "message": "无效的令牌类型",
                "details": None,
            },
        )

    user_id_str = payload.get("sub")
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_TOKEN_INVALID",
                "message": "令牌缺少用户标识",
                "details": None,
            },
        )

    try:
        user_id = UUID(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_TOKEN_INVALID",
                "message": "无效的用户标识",
                "details": None,
            },
        )

    result = await db.execute(
        select(User).options(selectinload(User.refresh_tokens)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_TOKEN_INVALID",
                "message": "用户不存在",
                "details": None,
            },
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_INACTIVE_USER",
                "message": "用户已被停用",
                "details": None,
            },
        )

    if user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_INACTIVE_USER",
                "message": "用户已被删除",
                "details": None,
            },
        )

    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Dependency: require an active (non-deleted, non-disabled) user."""
    return current_user


def require_roles(*roles: UserRole):
    """Factory: create a dependency that requires one of the given roles."""

    async def role_checker(
        current_user: User = Depends(get_current_active_user),
    ) -> User:
        if current_user.role not in roles:
            allowed = ", ".join(ROLE_LABELS.get(r, r.value) for r in roles)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "AUTH_PERMISSION_DENIED",
                    "message": f"需要以下角色之一：{allowed}",
                    "details": None,
                },
            )
        return current_user

    return role_checker


require_admin = require_roles(UserRole.ADMIN)
