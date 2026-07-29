"""Integration tests for customer management."""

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


class TestCreateCustomer:
    """POST /customers tests."""

    async def test_admin_can_create_customer(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/customers",
            json={
                "customer_code": "NIKE",
                "name": "Nike Inc",
                "short_name": "Nike",
                "country_region": "USA",
                "contact_name": "John Smith",
                "contact_email": "john@nike.com",
                "is_active": True,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["customer_code"] == "NIKE"
        assert data["name"] == "Nike Inc"
        assert data["contact_name"] == "John Smith"

    async def test_business_can_create_customer(
        self, client_with_db: AsyncClient, business_user
    ):
        user, password = business_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/customers",
            json={
                "customer_code": "ADIDAS",
                "name": "Adidas AG",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        assert response.json()["owner_user_id"] == str(user.id)

    async def test_customer_code_auto_uppercase(
        self, client_with_db: AsyncClient, admin_user
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/customers",
            json={
                "customer_code": " lowercase ",
                "name": "Lowercase Corp",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        assert response.json()["customer_code"] == "LOWERCASE"

    async def test_duplicate_code_rejected(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        await client_with_db.post(
            "/api/v1/customers",
            json={"customer_code": "UNIQUE", "name": "First"},
            headers={"Authorization": f"Bearer {token}"},
        )

        response = await client_with_db.post(
            "/api/v1/customers",
            json={"customer_code": "UNIQUE", "name": "Second"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "CUSTOMER_CODE_EXISTS"

    async def test_code_with_spaces_rejected(self, client_with_db: AsyncClient, admin_user):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/customers",
            json={"customer_code": "CODE WITH SPACES", "name": "Test"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 400

    async def test_production_role_cannot_create(
        self, client_with_db: AsyncClient, admin_user
    ):
        """MATERIAL role cannot create customers."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "testmaterial",
                "display_name": "Material Worker",
                "role": "MATERIAL",
                "initial_password": "testpass123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201

        # Login as MATERIAL user
        mat_token = await _login(client_with_db, "testmaterial", "testpass123")

        response = await client_with_db.post(
            "/api/v1/customers",
            json={"customer_code": "PUMA", "name": "Puma SE"},
            headers={"Authorization": f"Bearer {mat_token}"},
        )
        assert response.status_code == 403


class TestCustomerList:
    """GET /customers tests."""

    async def test_list_customers(self, client_with_db: AsyncClient, admin_user, test_customer):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.get(
            "/api/v1/customers",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        assert "items" in data
        assert data["page"] == 1

    async def test_production_role_sees_limited_fields(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        """MATERIAL role should not see contact fields."""
        # Create MATERIAL user
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "matviewer",
                "display_name": "Mat Viewer",
                "role": "MATERIAL",
                "initial_password": "testpass123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        mat_token = await _login(client_with_db, "matviewer", "testpass123")

        response = await client_with_db.get(
            f"/api/v1/customers/{test_customer.id}",
            headers={"Authorization": f"Bearer {mat_token}"},
        )
        assert response.status_code == 200
        data = response.json()
        # Should have basic fields
        assert data["customer_code"] == "TESTCUST"
        assert data["name"] == "Test Customer Ltd"
        # Should NOT have contact fields
        assert "contact_name" not in data or data.get("contact_name") is None
        assert "contact_email" not in data or data.get("contact_email") is None

    async def test_keyword_search(self, client_with_db: AsyncClient, admin_user, test_customer):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.get(
            "/api/v1/customers?keyword=Test",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["total"] >= 1

        response2 = await client_with_db.get(
            "/api/v1/customers?keyword=NONEXISTENT",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response2.json()["total"] == 0


class TestUpdateCustomer:
    """PATCH /customers/{id} tests."""

    async def test_admin_can_update_customer(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.patch(
            f"/api/v1/customers/{test_customer.id}",
            json={"name": "Updated Name Ltd"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["name"] == "Updated Name Ltd"

    async def test_admin_can_clear_nullable_contact_field(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)
        url = f"/api/v1/customers/{test_customer.id}"

        set_response = await client_with_db.patch(
            url,
            json={"contact_name": "Temporary Contact"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert set_response.status_code == 200

        clear_response = await client_with_db.patch(
            url,
            json={"contact_name": None},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert clear_response.status_code == 200
        assert clear_response.json()["contact_name"] is None

    async def test_production_role_cannot_update(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Create CUTTING user
        await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "cutter",
                "display_name": "Cutter",
                "role": "CUTTING",
                "initial_password": "testpass123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        cut_token = await _login(client_with_db, "cutter", "testpass123")

        response = await client_with_db.patch(
            f"/api/v1/customers/{test_customer.id}",
            json={"name": "Hacked"},
            headers={"Authorization": f"Bearer {cut_token}"},
        )
        assert response.status_code == 403


class TestActivateDeactivate:
    """POST /customers/{id}/activate and /deactivate tests."""

    async def test_admin_can_deactivate(self, client_with_db: AsyncClient, admin_user, test_customer):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            f"/api/v1/customers/{test_customer.id}/deactivate",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

        # Verify deactivated
        get_resp = await client_with_db.get(
            f"/api/v1/customers/{test_customer.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert get_resp.json()["is_active"] is False

    async def test_admin_can_reactivate(self, client_with_db: AsyncClient, admin_user, test_customer):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # First deactivate
        await client_with_db.post(
            f"/api/v1/customers/{test_customer.id}/deactivate",
            headers={"Authorization": f"Bearer {token}"},
        )

        # Then activate
        response = await client_with_db.post(
            f"/api/v1/customers/{test_customer.id}/activate",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

        get_resp = await client_with_db.get(
            f"/api/v1/customers/{test_customer.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert get_resp.json()["is_active"] is True

    async def test_non_admin_cannot_deactivate(
        self, client_with_db: AsyncClient, business_user, test_customer
    ):
        user, password = business_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            f"/api/v1/customers/{test_customer.id}/deactivate",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403
