"""Integration tests for authentication flow (requires PostgreSQL)."""

import pytest
from httpx import AsyncClient


pytestmark = pytest.mark.asyncio


class TestLogin:
    """Login endpoint tests."""

    async def test_login_success(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        response = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] > 0
        assert data["user"]["username"] == user.username
        assert data["user"]["role"] == "ADMIN"
        assert "password_hash" not in str(data)

    async def test_login_wrong_password(self, client_with_db: AsyncClient, admin_user):
        user, _ = admin_user
        response = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": "wrongpassword"},
        )
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "AUTH_INVALID_CREDENTIALS"

    async def test_login_nonexistent_user_same_error(self, client_with_db: AsyncClient):
        """Non-existent user and wrong password return the same error."""
        response = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": "no_such_user", "password": "anything"},
        )
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "AUTH_INVALID_CREDENTIALS"

    async def test_inactive_user_cannot_login(self, client_with_db: AsyncClient, inactive_user):
        user, password = inactive_user
        response = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "AUTH_INACTIVE_USER"

    async def test_login_returns_user_info(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        response = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        data = response.json()
        assert data["user"]["id"] == str(user.id)
        assert data["user"]["display_name"] == user.display_name
        assert "role_label" in data["user"]

    async def test_login_normalizes_username_case(self, client_with_db: AsyncClient, admin_user):
        """Login should be case-insensitive."""
        user, password = admin_user
        response = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username.upper(), "password": password},
        )
        assert response.status_code == 200


class TestGetCurrentUser:
    """GET /auth/me tests."""

    async def test_me_with_valid_token(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        token = login_resp.json()["access_token"]

        me_resp = await client_with_db.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_resp.status_code == 200
        data = me_resp.json()
        assert data["username"] == user.username
        assert "password_hash" not in data

    async def test_me_without_token(self, client_with_db: AsyncClient):
        response = await client_with_db.get("/api/v1/auth/me")
        assert response.status_code == 401

    async def test_me_with_expired_token(self, client_with_db: AsyncClient):
        """Token with past expiry should be rejected."""
        from app.core.security import create_access_token
        from datetime import timedelta
        expired = create_access_token("some-user-id", "ADMIN", expires_delta=timedelta(seconds=-1))
        response = await client_with_db.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired}"},
        )
        assert response.status_code == 401

    async def test_refresh_token_rejected_for_me(self, client_with_db: AsyncClient, admin_user):
        """Refresh token should not work as access token."""
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        refresh_token = login_resp.json()["refresh_token"]

        response = await client_with_db.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {refresh_token}"},
        )
        assert response.status_code == 401


class TestTokenRefresh:
    """Token refresh endpoint tests."""

    async def test_refresh_success(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        refresh_token = login_resp.json()["refresh_token"]
        old_access = login_resp.json()["access_token"]

        refresh_resp = await client_with_db.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert refresh_resp.status_code == 200
        data = refresh_resp.json()
        assert data["access_token"] != old_access
        assert data["refresh_token"] != refresh_token

    async def test_old_refresh_token_revoked_after_rotation(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        old_refresh = login_resp.json()["refresh_token"]

        # First refresh
        refresh_resp = await client_with_db.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert refresh_resp.status_code == 200

        # Second refresh with old token should fail
        second_resp = await client_with_db.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert second_resp.status_code == 401
        assert second_resp.json()["detail"]["code"] == "AUTH_REFRESH_REVOKED"

    async def test_access_token_rejected_for_refresh(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        access_token = login_resp.json()["access_token"]

        response = await client_with_db.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": access_token},
        )
        assert response.status_code == 401

    async def test_invalid_refresh_token(self, client_with_db: AsyncClient):
        response = await client_with_db.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid-token-string"},
        )
        assert response.status_code == 401


class TestLogout:
    """Logout endpoint tests."""

    async def test_logout_success(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        access_token = login_resp.json()["access_token"]
        refresh_token = login_resp.json()["refresh_token"]

        logout_resp = await client_with_db.post(
            "/api/v1/auth/logout",
            json={"refresh_token": refresh_token},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert logout_resp.status_code == 200

        # Token should no longer work for refresh
        refresh_resp = await client_with_db.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert refresh_resp.status_code == 401

    async def test_double_logout_idempotent(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        access_token = login_resp.json()["access_token"]
        refresh_token = login_resp.json()["refresh_token"]

        # First logout
        await client_with_db.post(
            "/api/v1/auth/logout",
            json={"refresh_token": refresh_token},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        # Second logout — should succeed (idempotent)
        second = await client_with_db.post(
            "/api/v1/auth/logout",
            json={"refresh_token": refresh_token},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert second.status_code == 200


class TestChangePassword:
    """Change password endpoint tests."""

    async def test_change_password_success(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        token = login_resp.json()["access_token"]
        change_resp = await client_with_db.post(
            "/api/v1/auth/change-password",
            json={"current_password": password, "new_password": "NewSecurePass1"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert change_resp.status_code == 200

        # Old password should not work
        login_fail = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        assert login_fail.status_code == 401

        # New password should work
        login_ok = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": "NewSecurePass1"},
        )
        assert login_ok.status_code == 200

    async def test_old_refresh_tokens_revoked_after_password_change(
        self, client_with_db: AsyncClient, admin_user
    ):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        token = login_resp.json()["access_token"]
        old_refresh = login_resp.json()["refresh_token"]

        await client_with_db.post(
            "/api/v1/auth/change-password",
            json={"current_password": password, "new_password": "NewSecurePass1"},
            headers={"Authorization": f"Bearer {token}"},
        )

        # Old refresh should be revoked
        refresh_resp = await client_with_db.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert refresh_resp.status_code == 401

    async def test_wrong_current_password_rejected(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        login_resp = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": password},
        )
        token = login_resp.json()["access_token"]

        response = await client_with_db.post(
            "/api/v1/auth/change-password",
            json={"current_password": "wrongpassword", "new_password": "NewSecurePass1"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 400
