"""Audit log service — centralized audit trail writing."""

import uuid
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog


class AuditService:
    """Centralized service for writing audit log entries.

    Audit logs are immutable. This service only writes — never updates or deletes.
    """

    # Known actions
    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    USER_CREATED = "USER_CREATED"
    USER_UPDATED = "USER_UPDATED"
    USER_ACTIVATED = "USER_ACTIVATED"
    USER_DEACTIVATED = "USER_DEACTIVATED"
    USER_ROLE_CHANGED = "USER_ROLE_CHANGED"
    USER_PASSWORD_RESET = "USER_PASSWORD_RESET"
    REFRESH_TOKEN_REUSED = "REFRESH_TOKEN_REUSED"
    REFRESH_TOKEN_REVOKED = "REFRESH_TOKEN_REVOKED"

    # Fields that must never appear in audit data
    SENSITIVE_FIELDS = {
        "password",
        "password_hash",
        "access_token",
        "refresh_token",
        "token",
        "secret_key",
        "app_secret",
    }

    @staticmethod
    def _sanitize(data: Optional[dict]) -> Optional[dict]:
        """Recursively redact sensitive values from an audit payload."""
        if data is None:
            return None

        def sanitize_value(value: Any) -> Any:
            if isinstance(value, dict):
                return {
                    key: (
                        "***REDACTED***"
                        if key.lower() in AuditService.SENSITIVE_FIELDS
                        else sanitize_value(item)
                    )
                    for key, item in value.items()
                }
            if isinstance(value, list):
                return [sanitize_value(item) for item in value]
            return value

        return sanitize_value(data)

    @staticmethod
    async def log(
        db: AsyncSession,
        *,
        action: str,
        summary: str,
        actor_user_id: Optional[uuid.UUID] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        before_data: Optional[dict] = None,
        after_data: Optional[dict] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> AuditLog:
        """Write a single audit log entry."""
        entry = AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            summary=summary,
            before_data=AuditService._sanitize(before_data),
            after_data=AuditService._sanitize(after_data),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
        )
        db.add(entry)
        await db.flush()
        return entry
