"""Authentication service: login, logout, refresh, password operations."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.core.config import settings
from app.models.refresh_token import RefreshToken
from app.models.user import ROLE_LABELS, User


class AuthService:
    """Handles authentication operations."""

    @staticmethod
    async def authenticate(
        db: AsyncSession,
        username: str,
        password: str,
        *,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[User, str, str]:
        """Authenticate a user by username and password.

        Returns (user, access_token, refresh_token_raw).
        Raises HTTPException on failure.
        """
        from app.services.audit import AuditService

        # Normalize username to lowercase for login
        normalized = username.strip().lower()

        result = await db.execute(
            select(User).where(User.username == normalized)
        )
        user = result.scalar_one_or_none()

        # Uniform error — don't reveal if user exists
        if user is None or not verify_password(password, user.password_hash):
            await AuditService.log(
                db,
                action=AuditService.LOGIN_FAILED,
                summary=f"登录失败：用户名 {normalized}",
                resource_type="user",
                ip_address=ip_address,
                user_agent=user_agent,
            )
            # This security event must survive the HTTPException rollback.
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "code": "AUTH_INVALID_CREDENTIALS",
                    "message": "用户名或密码错误",
                    "details": None,
                },
            )

        # Check if user can log in
        if not user.is_active:
            await AuditService.log(
                db,
                action=AuditService.LOGIN_FAILED,
                summary=f"已停用用户尝试登录：{user.username}",
                actor_user_id=user.id,
                resource_type="user",
                resource_id=str(user.id),
                ip_address=ip_address,
                user_agent=user_agent,
            )
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "AUTH_INACTIVE_USER",
                    "message": "用户已被停用",
                    "details": None,
                },
            )

        if user.deleted_at is not None:
            await AuditService.log(
                db,
                action=AuditService.LOGIN_FAILED,
                summary=f"已删除用户尝试登录：{user.username}",
                actor_user_id=user.id,
                resource_type="user",
                resource_id=str(user.id),
                ip_address=ip_address,
                user_agent=user_agent,
            )
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "AUTH_INACTIVE_USER",
                    "message": "用户已被删除",
                    "details": None,
                },
            )

        # Update last login
        user.last_login_at = datetime.now(timezone.utc)

        # Create tokens
        access_token = create_access_token(user.id, user.role.value)
        refresh_token_raw = generate_refresh_token()
        refresh_token_hash = hash_refresh_token(refresh_token_raw)

        # Store refresh token
        rt = RefreshToken(
            user_id=user.id,
            token_hash=refresh_token_hash,
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            created_ip=ip_address,
            user_agent=user_agent,
        )
        db.add(rt)

        await AuditService.log(
            db,
            action=AuditService.LOGIN_SUCCESS,
            summary=f"用户登录成功：{user.username}",
            actor_user_id=user.id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return user, access_token, refresh_token_raw

    @staticmethod
    async def refresh_tokens(
        db: AsyncSession,
        refresh_token_raw: str,
        *,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[str, str]:
        """Rotate refresh token: revoke old, create new, return new access + refresh."""
        from app.services.audit import AuditService

        token_hash = hash_refresh_token(refresh_token_raw)

        result = await db.execute(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )
        existing = result.scalar_one_or_none()

        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "code": "AUTH_REFRESH_REVOKED",
                    "message": "刷新令牌无效",
                    "details": None,
                },
            )

        # Check if already revoked (possible token reuse — security event)
        if existing.revoked_at is not None:
            # Revoke ALL refresh tokens for this user as precaution
            await db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == existing.user_id)
                .where(RefreshToken.revoked_at.is_(None))
                .values(revoked_at=datetime.now(timezone.utc))
            )
            await AuditService.log(
                db,
                action=AuditService.REFRESH_TOKEN_REUSED,
                summary=f"检测到已撤销刷新令牌被重复使用：user_id={existing.user_id}",
                actor_user_id=existing.user_id,
                resource_type="refresh_token",
                resource_id=str(existing.id),
                ip_address=ip_address,
                user_agent=user_agent,
            )
            await db.flush()
            # Persist family revocation and the reuse audit event before rejecting.
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "code": "AUTH_REFRESH_REVOKED",
                    "message": "刷新令牌已被撤销",
                    "details": None,
                },
            )

        # Check expiry
        if existing.expires_at < datetime.now(timezone.utc):
            existing.revoked_at = datetime.now(timezone.utc)
            await db.flush()
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "code": "AUTH_TOKEN_EXPIRED",
                    "message": "刷新令牌已过期",
                    "details": None,
                },
            )

        # Check user still active
        result_user = await db.execute(
            select(User).where(User.id == existing.user_id)
        )
        user = result_user.scalar_one_or_none()
        if user is None or not user.is_active or user.deleted_at is not None:
            existing.revoked_at = datetime.now(timezone.utc)
            await db.flush()
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "AUTH_INACTIVE_USER",
                    "message": "用户已被停用或删除",
                    "details": None,
                },
            )

        # Revoke old token
        existing.revoked_at = datetime.now(timezone.utc)

        # Create new tokens
        new_access_token = create_access_token(user.id, user.role.value)
        new_refresh_token_raw = generate_refresh_token()
        new_token_hash = hash_refresh_token(new_refresh_token_raw)

        new_rt = RefreshToken(
            user_id=user.id,
            token_hash=new_token_hash,
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            created_ip=ip_address,
            user_agent=user_agent,
        )
        db.add(new_rt)
        await db.flush()

        # Link old token to new
        existing.replaced_by_token_id = new_rt.id
        await db.flush()

        return new_access_token, new_refresh_token_raw

    @staticmethod
    async def revoke_refresh_token(
        db: AsyncSession,
        refresh_token_raw: str,
    ) -> None:
        """Revoke a specific refresh token. Idempotent — never errors on missing/non-existent."""
        token_hash = hash_refresh_token(refresh_token_raw)
        result = await db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        existing = result.scalar_one_or_none()
        if existing is not None and existing.revoked_at is None:
            existing.revoked_at = datetime.now(timezone.utc)
            await db.flush()

    @staticmethod
    async def revoke_all_user_tokens(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> int:
        """Revoke all active refresh tokens for a user. Returns count of revoked tokens."""
        result = await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id)
            .where(RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
        await db.flush()
        return result.rowcount

    @staticmethod
    async def change_password(
        db: AsyncSession,
        user: User,
        current_password: str,
        new_password: str,
        *,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> None:
        """Change a user's password. Verifies current password, revokes all tokens.

        Raises HTTPException if current password is wrong.
        """
        from app.services.audit import AuditService

        if not verify_password(current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "AUTH_INVALID_CREDENTIALS",
                    "message": "当前密码不正确",
                    "details": None,
                },
            )

        user.password_hash = hash_password(new_password)
        user.password_changed_at = datetime.now(timezone.utc)

        await AuthService.revoke_all_user_tokens(db, user.id)

        await AuditService.log(
            db,
            action=AuditService.PASSWORD_CHANGED,
            summary=f"用户修改密码：{user.username}",
            actor_user_id=user.id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )

    @staticmethod
    def user_to_response(user: User) -> dict:
        """Convert a User model to a safe API response dict."""
        return {
            "id": str(user.id),
            "username": user.username,
            "display_name": user.display_name,
            "role": user.role.value,
            "role_label": ROLE_LABELS.get(user.role, user.role.value),
            "is_active": user.is_active,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }
