"""User management service."""

import uuid
from datetime import datetime, timezone
from typing import Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import ROLE_LABELS, User, UserRole


class UserService:
    """Handles user CRUD and management operations."""

    @staticmethod
    async def list_users(
        db: AsyncSession,
        *,
        page: int = 1,
        page_size: int = 20,
        username: Optional[str] = None,
        display_name: Optional[str] = None,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
    ) -> tuple[Sequence[User], int]:
        """List users with pagination and filtering."""
        query = select(User).where(User.deleted_at.is_(None))

        if username:
            query = query.where(User.username.ilike(f"%{username}%"))
        if display_name:
            query = query.where(User.display_name.ilike(f"%{display_name}%"))
        if role:
            query = query.where(User.role == role)
        if is_active is not None:
            query = query.where(User.is_active == is_active)

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await db.execute(count_query)
        total = total_result.scalar() or 0

        # Paginate
        query = query.order_by(User.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await db.execute(query)
        users = result.scalars().all()

        return users, total

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> User:
        """Get a non-deleted user by ID. Raises 404 if not found."""
        result = await db.execute(
            select(User).where(User.id == user_id).where(User.deleted_at.is_(None))
        )
        user = result.scalar_one_or_none()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "USER_NOT_FOUND",
                    "message": "用户不存在",
                    "details": None,
                },
            )
        return user

    @staticmethod
    async def create_user(
        db: AsyncSession,
        *,
        username: str,
        display_name: str,
        role: UserRole,
        password: str,
        is_active: bool = True,
        created_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> User:
        """Create a new user."""
        from app.services.audit import AuditService

        normalized = username.strip().lower()

        # Validate username characters
        if not normalized.replace("_", "").replace("-", "").replace(".", "").isalnum():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "用户名只能包含字母、数字、下划线、连字符和点号",
                    "details": None,
                },
            )

        if len(normalized) < 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "用户名至少需要3个字符",
                    "details": None,
                },
            )

        # Check uniqueness
        result = await db.execute(
            select(User).where(User.username == normalized)
        )
        if result.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "USERNAME_ALREADY_EXISTS",
                    "message": "用户名已存在",
                    "details": None,
                },
            )

        # Validate password strength
        if len(password) < 8:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "密码至少需要8个字符",
                    "details": None,
                },
            )

        if len(password) > 128:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "密码不能超过128个字符",
                    "details": None,
                },
            )

        user = User(
            username=normalized,
            display_name=display_name.strip(),
            password_hash=hash_password(password),
            role=role,
            is_active=is_active,
            created_by=created_by,
        )
        db.add(user)
        await db.flush()

        await AuditService.log(
            db,
            action=AuditService.USER_CREATED,
            summary=f"创建用户：{user.username}，角色：{ROLE_LABELS.get(role, role.value)}",
            actor_user_id=created_by,
            resource_type="user",
            resource_id=str(user.id),
            after_data={"username": normalized, "role": role.value, "is_active": is_active},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return user

    @staticmethod
    async def update_user(
        db: AsyncSession,
        user: User,
        *,
        display_name: Optional[str] = None,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
        updated_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> User:
        """Update a user's profile. Does NOT change password."""
        from app.services.audit import AuditService

        before = {
            "display_name": user.display_name,
            "role": user.role.value,
            "is_active": user.is_active,
        }
        changes: list[str] = []

        if display_name is not None:
            user.display_name = display_name.strip()
            changes.append(f"display_name: {before['display_name']} -> {user.display_name}")

        if role is not None:
            old_role = user.role
            user.role = role
            changes.append(f"role: {old_role.value} -> {role.value}")
            if old_role != role:
                await AuditService.log(
                    db,
                    action=AuditService.USER_ROLE_CHANGED,
                    summary=f"用户角色变更：{user.username}，{ROLE_LABELS.get(old_role, old_role.value)} → {ROLE_LABELS.get(role, role.value)}",
                    actor_user_id=updated_by,
                    resource_type="user",
                    resource_id=str(user.id),
                    before_data={"role": old_role.value},
                    after_data={"role": role.value},
                    ip_address=ip_address,
                    user_agent=user_agent,
                )

        if is_active is not None:
            user.is_active = is_active
            changes.append(f"is_active: {before['is_active']} -> {is_active}")
            if is_active and not before["is_active"]:
                await AuditService.log(
                    db,
                    action=AuditService.USER_ACTIVATED,
                    summary=f"启用用户：{user.username}",
                    actor_user_id=updated_by,
                    resource_type="user",
                    resource_id=str(user.id),
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
            elif not is_active and before["is_active"]:
                await AuditService.log(
                    db,
                    action=AuditService.USER_DEACTIVATED,
                    summary=f"停用用户：{user.username}",
                    actor_user_id=updated_by,
                    resource_type="user",
                    resource_id=str(user.id),
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
                # Revoke all tokens when deactivating
                from app.services.auth import AuthService
                await AuthService.revoke_all_user_tokens(db, user.id)

        user.updated_by = updated_by

        if changes:
            await AuditService.log(
                db,
                action=AuditService.USER_UPDATED,
                summary=f"更新用户：{user.username}，变更：{'; '.join(changes)}",
                actor_user_id=updated_by,
                resource_type="user",
                resource_id=str(user.id),
                before_data=before,
                after_data={
                    "display_name": user.display_name,
                    "role": user.role.value,
                    "is_active": user.is_active,
                },
                ip_address=ip_address,
                user_agent=user_agent,
            )

        await db.flush()
        return user

    @staticmethod
    async def reset_password(
        db: AsyncSession,
        user: User,
        new_password: str,
        *,
        reset_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> None:
        """Admin resets a user's password. Revokes all tokens."""
        from app.services.audit import AuditService
        from app.services.auth import AuthService

        if len(new_password) < 8:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "密码至少需要8个字符",
                    "details": None,
                },
            )

        if len(new_password) > 128:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "密码不能超过128个字符",
                    "details": None,
                },
            )

        user.password_hash = hash_password(new_password)
        user.password_changed_at = datetime.now(timezone.utc)

        await AuthService.revoke_all_user_tokens(db, user.id)

        await AuditService.log(
            db,
            action=AuditService.USER_PASSWORD_RESET,
            summary=f"管理员重置密码：{user.username}",
            actor_user_id=reset_by,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )

    @staticmethod
    async def soft_delete_user(
        db: AsyncSession,
        user: User,
        *,
        deleted_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> None:
        """Soft delete a user (set deleted_at)."""
        from app.services.audit import AuditService
        from app.services.auth import AuthService

        user.deleted_at = datetime.now(timezone.utc)
        user.is_active = False

        await AuthService.revoke_all_user_tokens(db, user.id)

        await AuditService.log(
            db,
            action=AuditService.USER_DEACTIVATED,
            summary=f"删除用户（软删除）：{user.username}",
            actor_user_id=deleted_by,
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
            "updated_at": user.updated_at.isoformat() if user.updated_at else None,
            "deleted_at": user.deleted_at.isoformat() if user.deleted_at else None,
        }
