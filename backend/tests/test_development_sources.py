"""Integration tests for development source management."""

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def _login(client: AsyncClient, username: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


class TestAddSource:
    """POST /development-items/{id}/sources tests."""

    async def test_admin_can_add_source(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            json={
                "source_type": "EXCEL",
                "original_filename": "specs.xlsx",
                "external_reference": "Email from customer 2026-07-28",
                "notes": "Contains size specs",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["source_type"] == "EXCEL"
        assert data["original_filename"] == "specs.xlsx"
        assert data["development_item_id"] == str(test_development_item.id)

    async def test_business_can_add_to_own_item(
        self, client_with_db: AsyncClient, admin_user, business_user, test_customer
    ):
        """BUSINESS owner can add sources to items they own."""
        admin, admin_pass = admin_user
        admin_token = await _login(client_with_db, admin.username, admin_pass)
        biz, biz_pass = business_user

        # Create an item owned by the business user
        resp = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "BIZ-ITEM",
                "owner_user_id": str(biz.id),
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        item_id = resp.json()["id"]

        biz_token = await _login(client_with_db, biz.username, biz_pass)

        response = await client_with_db.post(
            f"/api/v1/development-items/{item_id}/sources",
            json={"source_type": "PDF", "original_filename": "design.pdf"},
            headers={"Authorization": f"Bearer {biz_token}"},
        )
        assert response.status_code == 201

    async def test_non_owner_business_cannot_add_source(
        self, client_with_db: AsyncClient, admin_user, business_user, test_customer
    ):
        """BUSINESS user cannot add sources to items they don't own."""
        admin, admin_pass = admin_user
        admin_token = await _login(client_with_db, admin.username, admin_pass)
        biz, biz_pass = business_user

        # Create an item NOT owned by the business user
        resp = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "ADMIN-ITEM",
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        item_id = resp.json()["id"]

        biz_token = await _login(client_with_db, biz.username, biz_pass)

        response = await client_with_db.post(
            f"/api/v1/development-items/{item_id}/sources",
            json={"source_type": "PDF", "original_filename": "design.pdf"},
            headers={"Authorization": f"Bearer {biz_token}"},
        )
        assert response.status_code == 403


class TestListSources:
    """GET /development-items/{id}/sources tests."""

    async def test_list_sources(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Add a source first
        await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            json={"source_type": "IMAGE", "original_filename": "photo.jpg"},
            headers={"Authorization": f"Bearer {token}"},
        )

        response = await client_with_db.get(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        assert len(data["items"]) >= 1

    async def test_production_can_view_sources(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        """Production roles can view source materials (read-only access)."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Add a source
        await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            json={"source_type": "IMAGE", "original_filename": "photo.jpg"},
            headers={"Authorization": f"Bearer {token}"},
        )

        # Create CUTTING user
        await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "cutview",
                "display_name": "Cut Viewer",
                "role": "CUTTING",
                "initial_password": "testpass123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        cut_token = await _login(client_with_db, "cutview", "testpass123")

        response = await client_with_db.get(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            headers={"Authorization": f"Bearer {cut_token}"},
        )
        assert response.status_code == 200


class TestDeleteSource:
    """DELETE /development-items/{id}/sources/{source_id} tests."""

    async def test_admin_can_delete_source(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Add source
        src_resp = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            json={"source_type": "IMAGE", "original_filename": "photo.jpg"},
            headers={"Authorization": f"Bearer {token}"},
        )
        source_id = src_resp.json()["id"]

        # Delete
        response = await client_with_db.delete(
            f"/api/v1/development-items/{test_development_item.id}/sources/{source_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

        # Verify deleted
        list_resp = await client_with_db.get(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert list_resp.json()["total"] == 0

    async def test_non_admin_cannot_delete(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        """CUTTING user cannot delete sources."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Add source
        src_resp = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            json={"source_type": "OTHER", "notes": "test"},
            headers={"Authorization": f"Bearer {token}"},
        )
        source_id = src_resp.json()["id"]

        # Create CUTTING user
        await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "cutdel",
                "display_name": "Cut Delete",
                "role": "CUTTING",
                "initial_password": "testpass123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        cut_token = await _login(client_with_db, "cutdel", "testpass123")

        response = await client_with_db.delete(
            f"/api/v1/development-items/{test_development_item.id}/sources/{source_id}",
            headers={"Authorization": f"Bearer {cut_token}"},
        )
        assert response.status_code == 403


class TestPathTraversalRejected:
    """Security: storage_path validation."""

    async def test_double_dot_rejected(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            json={
                "source_type": "PDF",
                "storage_path": "../../etc/passwd",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422  # Pydantic validation error

    async def test_absolute_path_rejected(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/sources",
            json={
                "source_type": "PDF",
                "storage_path": "/etc/passwd",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422
