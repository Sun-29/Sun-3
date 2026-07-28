"""Integration tests for user management (requires PostgreSQL)."""

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def _login(client: AsyncClient, username: str, password: str) -> str:
    """Helper: login and return access_token."""
    resp = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


class TestCreateUser:
    """POST /users tests."""

    async def test_admin_can_create_user(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "newuser",
                "display_name": "New User",
                "role": "BUSINESS",
                "initial_password": "secure123",
                "is_active": True,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["username"] == "newuser"
        assert data["role"] == "BUSINESS"
        assert "password_hash" not in data

    async def test_non_admin_cannot_create_user(
        self, client_with_db: AsyncClient, business_user
    ):
        user, password = business_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "newuser",
                "display_name": "New",
                "role": "BUSINESS",
                "initial_password": "secure123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403

    async def test_duplicate_username_rejected(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Create first user
        await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "duplicate",
                "display_name": "First",
                "role": "BUSINESS",
                "initial_password": "secure123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        # Duplicate
        response = await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "duplicate",
                "display_name": "Second",
                "role": "BUSINESS",
                "initial_password": "secure123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "USERNAME_ALREADY_EXISTS"

    async def test_username_normalized_to_lowercase(
        self, client_with_db: AsyncClient, admin_user
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "MixedCase",
                "display_name": "Test",
                "role": "BUSINESS",
                "initial_password": "secure123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        assert response.json()["username"] == "mixedcase"

    async def test_short_password_rejected(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "testuser2",
                "display_name": "Test",
                "role": "BUSINESS",
                "initial_password": "short",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

    async def test_invalid_username_characters_rejected(
        self, client_with_db: AsyncClient, admin_user
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "user name",
                "display_name": "Test",
                "role": "BUSINESS",
                "initial_password": "secure123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 400


class TestUserList:
    """GET /users tests."""

    async def test_admin_can_list_users(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.get(
            "/api/v1/users",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert data["total"] >= 1
        # No password_hash in response
        for item in data["items"]:
            assert "password_hash" not in item


class TestUpdateUser:
    """PATCH /users/{id} tests."""

    async def test_admin_cannot_deactivate_self(
        self, client_with_db: AsyncClient, admin_user
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.patch(
            f"/api/v1/users/{user.id}",
            json={"is_active": False},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 400
        assert "停用自己" in response.json()["detail"]["message"]

    async def test_cannot_deactivate_last_admin(
        self, client_with_db: AsyncClient, admin_user
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.patch(
            f"/api/v1/users/{user.id}",
            json={"role": "BUSINESS"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "LAST_ADMIN_PROTECTED"


class TestPasswordReset:
    """POST /users/{id}/reset-password tests."""

    async def test_admin_can_reset_password(
        self, client_with_db: AsyncClient, admin_user, business_user
    ):
        admin, admin_pass = admin_user
        biz_user, biz_pass = business_user
        token = await _login(client_with_db, admin.username, admin_pass)

        response = await client_with_db.post(
            f"/api/v1/users/{biz_user.id}/reset-password",
            json={"new_password": "NewBizPass123"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

        # Old password should not work
        login_fail = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": biz_user.username, "password": biz_pass},
        )
        assert login_fail.status_code == 401

        # New password should work
        login_ok = await client_with_db.post(
            "/api/v1/auth/login",
            json={"username": biz_user.username, "password": "NewBizPass123"},
        )
        assert login_ok.status_code == 200
