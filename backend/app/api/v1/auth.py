"""Authentication API endpoints."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.permissions import get_current_active_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    RefreshRequest,
    RefreshResponse,
    UserBrief,
)
from app.services.auth import AuthService

router = APIRouter(tags=["auth"])


def _client_ip(request: Request) -> str | None:
    """Extract client IP from request."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("User-Agent")


@router.post("/auth/login", response_model=LoginResponse)
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Authenticate with username and password."""
    user, access_token, refresh_token = await AuthService.authenticate(
        db,
        username=body.username,
        password=body.password,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserBrief(**AuthService.user_to_response(user)),
    )


@router.post("/auth/refresh", response_model=RefreshResponse)
async def refresh(
    body: RefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> RefreshResponse:
    """Refresh access token using a valid refresh token."""
    access_token, refresh_token = await AuthService.refresh_tokens(
        db,
        refresh_token_raw=body.refresh_token,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    return RefreshResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/auth/logout")
async def logout(
    body: LogoutRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Log out by revoking the current refresh token. Idempotent."""
    from app.services.audit import AuditService

    # Extract current user from token if available
    current_user = None
    try:
        current_user = await get_current_active_user(request=request, db=db)
    except Exception:
        pass

    await AuthService.revoke_refresh_token(db, body.refresh_token)

    if current_user:
        await AuditService.log(
            db,
            action=AuditService.LOGOUT,
            summary=f"用户退出登录：{current_user.username}",
            actor_user_id=current_user.id,
            resource_type="user",
            resource_id=str(current_user.id),
            ip_address=_client_ip(request),
            user_agent=_user_agent(request),
        )

    await db.commit()
    return {"code": 200, "message": "退出成功"}


@router.get("/auth/me", response_model=UserBrief)
async def get_me(
    current_user: User = Depends(get_current_active_user),
) -> UserBrief:
    """Return the current authenticated user's profile."""
    return UserBrief(**AuthService.user_to_response(current_user))


@router.post("/auth/change-password")
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Change the current user's password."""
    await AuthService.change_password(
        db,
        user=current_user,
        current_password=body.current_password,
        new_password=body.new_password,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "密码修改成功"}
