"""Integration tests for development item management."""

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


class TestCreateDevelopmentItem:
    """POST /development-items tests."""

    async def test_admin_can_create_item(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "DEV-100",
                "customer_style_no": "CS-100",
                "product_name": "Classic Pump",
                "sample_quantity": 3,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["internal_style_no"] == "DEV-100"
        assert data["display_style_no"] == "CS-100"  # Prefer customer style
        assert data["status"] == "DRAFT"
        assert data["status_label"] == "草稿"

    async def test_business_created_item_defaults_to_current_owner(
        self, client_with_db: AsyncClient, business_user, test_customer
    ):
        user, password = business_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "BIZ-OWNED-100",
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 201
        assert response.json()["owner_user_id"] == str(user.id)

    async def test_internal_style_auto_uppercase(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": " dev-200 ",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        assert response.json()["internal_style_no"] == "DEV-200"

    async def test_duplicate_internal_style_rejected(
        self, client_with_db: AsyncClient, admin_user, test_customer, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": test_development_item.internal_style_no,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "STYLE_NO_EXISTS"

    async def test_duplicate_customer_style_in_same_customer_rejected(
        self, client_with_db: AsyncClient, admin_user, test_customer, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "DEV-999",
                "customer_style_no": test_development_item.customer_style_no,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "CUSTOMER_STYLE_NO_EXISTS"

    async def test_different_customer_same_customer_style_allowed(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        """Different customers can have the same customer_style_no."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Create second customer
        cust_resp = await client_with_db.post(
            "/api/v1/customers",
            json={"customer_code": "NIKE2", "name": "Nike Two"},
            headers={"Authorization": f"Bearer {token}"},
        )
        cust2_id = cust_resp.json()["id"]

        # Same customer_style_no, different customer — should be OK
        response = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": cust2_id,
                "internal_style_no": "DEV-DIFF",
                "customer_style_no": test_development_item.customer_style_no,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201

    async def test_display_style_no_falls_back_to_internal(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        """When no customer_style_no, display_style_no equals internal_style_no."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "ONLY-INTERNAL",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["customer_style_no"] is None
        assert data["display_style_no"] == "ONLY-INTERNAL"

    async def test_non_create_role_cannot_create(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        """CUTTING role cannot create development items."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        await client_with_db.post(
            "/api/v1/users",
            json={
                "username": "cutter2",
                "display_name": "Cutter Two",
                "role": "CUTTING",
                "initial_password": "testpass123",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        cut_token = await _login(client_with_db, "cutter2", "testpass123")

        response = await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "DEV-NOPE",
            },
            headers={"Authorization": f"Bearer {cut_token}"},
        )
        assert response.status_code == 403


class TestDevelopmentItemList:
    """GET /development-items tests."""

    async def test_list_items(self, client_with_db: AsyncClient, admin_user, test_development_item):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.get(
            "/api/v1/development-items",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        assert len(data["items"]) >= 1
        item = data["items"][0]
        assert "display_style_no" in item
        assert "status_label" in item

    async def test_filter_by_status(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.get(
            "/api/v1/development-items?status=DRAFT",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        for item in response.json()["items"]:
            assert item["status"] == "DRAFT"

        response2 = await client_with_db.get(
            "/api/v1/development-items?status=CANCELLED",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response2.json()["total"] == 0

    async def test_filter_by_customer(
        self, client_with_db: AsyncClient, admin_user, test_customer, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.get(
            f"/api/v1/development-items?customer_id={test_customer.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.json()["total"] >= 1

        response2 = await client_with_db.get(
            "/api/v1/development-items?customer_id=00000000-0000-0000-0000-000000000000",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response2.json()["total"] == 0

    async def test_blocked_only_filter(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Create item without block
        await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "NO-BLOCK",
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        # blocked_only should return 0
        response = await client_with_db.get(
            "/api/v1/development-items?blocked_only=true",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        # All items with blocked_only=true should have blocked_reason
        for item in response.json()["items"]:
            assert item.get("blocked_reason") is not None
            assert item["blocked_reason"] != ""

    async def test_keyword_search(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.get(
            f"/api/v1/development-items?keyword={test_development_item.internal_style_no}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.json()["total"] >= 1


class TestStatusTransitions:
    """POST /development-items/{id}/status tests."""

    async def test_draft_to_pending_confirmation(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/status",
            json={"status": "PENDING_CONFIRMATION"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "PENDING_CONFIRMATION"

    async def test_draft_to_cancelled(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/status",
            json={"status": "CANCELLED"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "CANCELLED"

    async def test_cancelled_cannot_be_restored(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # Cancel it
        await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/status",
            json={"status": "CANCELLED"},
            headers={"Authorization": f"Bearer {token}"},
        )

        # Try to go back to DRAFT
        response = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/status",
            json={"status": "DRAFT"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "DEVELOPMENT_CANCELLED"

    async def test_invalid_transition_rejected(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        """DRAFT -> READY_FOR_INSTRUCTION is not allowed."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/status",
            json={"status": "READY_FOR_INSTRUCTION"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "INVALID_STATUS_TRANSITION"

    async def test_full_valid_flow(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        """DRAFT -> PENDING -> READY -> ON_HOLD -> PENDING -> READY."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)
        item_id = test_development_item.id
        url = f"/api/v1/development-items/{item_id}/status"

        # DRAFT -> PENDING_CONFIRMATION
        r = await client_with_db.post(
            url, json={"status": "PENDING_CONFIRMATION"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "PENDING_CONFIRMATION"

        # PENDING -> READY_FOR_INSTRUCTION
        r = await client_with_db.post(
            url, json={"status": "READY_FOR_INSTRUCTION"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "READY_FOR_INSTRUCTION"

        # READY -> ON_HOLD
        r = await client_with_db.post(
            url, json={"status": "ON_HOLD", "blocked_reason": "Waiting for materials"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "ON_HOLD"
        assert r.json()["blocked_reason"] == "Waiting for materials"

        # ON_HOLD -> PENDING_CONFIRMATION
        r = await client_with_db.post(
            url, json={"status": "PENDING_CONFIRMATION"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "PENDING_CONFIRMATION"
        # blocked_reason should be cleared
        assert r.json()["blocked_reason"] is None

    async def test_direct_status_patch_blocked(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        """PATCH should not allow changing status directly."""
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        # The PATCH endpoint doesn't have a status field in its schema,
        # so this is enforced at the schema level.
        # Just verify PATCH doesn't change status
        response = await client_with_db.patch(
            f"/api/v1/development-items/{test_development_item.id}",
            json={"product_name": "Updated"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "DRAFT"  # Status unchanged

    async def test_patch_can_clear_nullable_target_date(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)
        url = f"/api/v1/development-items/{test_development_item.id}"

        set_response = await client_with_db.patch(
            url,
            json={"target_date": "2026-08-01T00:00:00+08:00"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert set_response.status_code == 200

        clear_response = await client_with_db.patch(
            url,
            json={"target_date": None},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert clear_response.status_code == 200
        assert clear_response.json()["target_date"] is None


class TestSoftDelete:
    """DELETE /development-items/{id} tests."""

    async def test_admin_can_soft_delete(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.delete(
            f"/api/v1/development-items/{test_development_item.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

        # Should not be found anymore
        get_resp = await client_with_db.get(
            f"/api/v1/development-items/{test_development_item.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert get_resp.status_code == 404

    async def test_non_admin_cannot_delete(
        self, client_with_db: AsyncClient, business_user, test_development_item
    ):
        user, password = business_user
        token = await _login(client_with_db, user.username, password)

        response = await client_with_db.delete(
            f"/api/v1/development-items/{test_development_item.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403


class TestAuditLogs:
    """Verify audit logs are generated for development operations."""

    async def test_create_generates_audit(
        self, client_with_db: AsyncClient, admin_user, test_customer
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        await client_with_db.post(
            "/api/v1/development-items",
            json={
                "customer_id": str(test_customer.id),
                "internal_style_no": "AUDIT-TEST",
            },
            headers={"Authorization": f"Bearer {token}"},
        )

        # Check audit logs
        audit_resp = await client_with_db.get(
            "/api/v1/audit-logs?action=DEVELOPMENT_CREATED",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert audit_resp.status_code == 200
        assert audit_resp.json()["total"] >= 1

    async def test_status_change_generates_audit(
        self, client_with_db: AsyncClient, admin_user, test_development_item
    ):
        user, password = admin_user
        token = await _login(client_with_db, user.username, password)

        await client_with_db.post(
            f"/api/v1/development-items/{test_development_item.id}/status",
            json={"status": "PENDING_CONFIRMATION"},
            headers={"Authorization": f"Bearer {token}"},
        )

        audit_resp = await client_with_db.get(
            "/api/v1/audit-logs?action=DEVELOPMENT_STATUS_CHANGED",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert audit_resp.status_code == 200
        assert audit_resp.json()["total"] >= 1
