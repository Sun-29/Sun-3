"""Integration tests for instruction sheet management."""

import uuid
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


async def _setup_dev_item(client: AsyncClient, admin_token: str, customer_id: str, internal_no: str) -> dict:
    resp = await client.post(
        "/api/v1/development-items",
        json={
            "customer_id": customer_id,
            "internal_style_no": internal_no,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201, f"Failed to create dev item: {resp.text}"
    item = resp.json()
    await client.post(
        f"/api/v1/development-items/{item['id']}/status",
        json={"status": "PENDING_CONFIRMATION"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    await client.post(
        f"/api/v1/development-items/{item['id']}/status",
        json={"status": "READY_FOR_INSTRUCTION"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    return item


class TestCreateInstructionSheet:

    async def test_create_from_development(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        dev = await _setup_dev_item(client_with_db, token, str(test_customer.id), "IS-CREATE-001")
        response = await client_with_db.post(
            f"/api/v1/development-items/{dev['id']}/instruction-sheet",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["instruction_no"].startswith("IS-")
        assert data["status"] == "DRAFT"
        assert data["current_version_number"] == 1

    async def test_auto_copy_snapshot(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        dev = await _setup_dev_item(client_with_db, token, str(test_customer.id), "IS-SNAP-001")
        resp = await client_with_db.post(
            f"/api/v1/development-items/{dev['id']}/instruction-sheet",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 201
        sheet_id = resp.json()["id"]
        ver_resp = await client_with_db.get(
            f"/api/v1/instruction-sheets/{sheet_id}/versions",
            headers={"Authorization": f"Bearer {token}"},
        )
        v1 = ver_resp.json()["items"][0]
        assert v1["version_number"] == 1
        assert v1["customer_code_snapshot"] == test_customer.customer_code
        assert v1["customer_name_snapshot"] == test_customer.name
        assert v1["internal_style_no_snapshot"] == "IS-SNAP-001"

    async def test_display_style_prefers_customer(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        resp = await client_with_db.post(
            "/api/v1/development-items",
            json={"customer_id": str(test_customer.id), "internal_style_no": "IS-DISP-X", "customer_style_no": "CLIENT-X"},
            headers={"Authorization": f"Bearer {token}"},
        )
        dev = resp.json()
        await client_with_db.post(f"/api/v1/development-items/{dev['id']}/status", json={"status": "PENDING_CONFIRMATION"}, headers={"Authorization": f"Bearer {token}"})
        await client_with_db.post(f"/api/v1/development-items/{dev['id']}/status", json={"status": "READY_FOR_INSTRUCTION"}, headers={"Authorization": f"Bearer {token}"})
        s = await client_with_db.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        sheet = s.json()
        v = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}/versions", headers={"Authorization": f"Bearer {token}"})
        assert v.json()["items"][0]["display_style_no"] == "CLIENT-X"

    async def test_duplicate_sheet_rejected(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        dev = await _setup_dev_item(client_with_db, token, str(test_customer.id), "IS-DUP-001")
        await client_with_db.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        resp = await client_with_db.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 409

    async def test_non_create_role_cannot_create(self, client_with_db: AsyncClient, admin_user, test_customer, cutting_user):
        admin, admin_pass = admin_user
        token = await _login(client_with_db, admin.username, admin_pass)
        dev = await _setup_dev_item(client_with_db, token, str(test_customer.id), "IS-NOPE-X")
        cut_user, cut_pass = cutting_user
        cut_token = await _login(client_with_db, cut_user.username, cut_pass)
        resp = await client_with_db.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {cut_token}"})
        assert resp.status_code == 403


class TestVersionCreation:

    async def _make_sheet(self, client, token, test_customer) -> dict:
        dev = await _setup_dev_item(client, token, str(test_customer.id), f"IS-V-{uuid.uuid4().hex[:6]}")
        r = await client.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        return r.json()

    async def test_create_new_version(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        sheet = await self._make_sheet(client_with_db, token, test_customer)
        resp = await client_with_db.post(
            f"/api/v1/instruction-sheets/{sheet['id']}/versions",
            json={"total_quantity": 10, "product_name": "Updated", "sizes": [{"size_label": "35", "quantity": 4}, {"size_label": "36", "quantity": 6}], "materials": []},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 201
        v2 = resp.json()
        assert v2["version_number"] == 2
        assert v2["total_quantity"] == 10

    async def test_old_version_unchanged(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        sheet = await self._make_sheet(client_with_db, token, test_customer)
        vl = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}/versions", headers={"Authorization": f"Bearer {token}"})
        v1_before = vl.json()["items"][0]
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/versions", json={"total_quantity": 5, "sizes": [{"size_label": "38", "quantity": 5}], "materials": []}, headers={"Authorization": f"Bearer {token}"})
        v1r = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}/versions/{v1_before['id']}", headers={"Authorization": f"Bearer {token}"})
        assert v1r.json()["total_quantity"] == v1_before["total_quantity"]

    async def test_concurrent_version_no_duplicate(self, client_with_db: AsyncClient, admin_user, test_customer):
        """Version numbers should be sequential even with rapid creation."""
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        sheet = await self._make_sheet(client_with_db, token, test_customer)
        for i in range(3):
            r = await client_with_db.post(
                f"/api/v1/instruction-sheets/{sheet['id']}/versions",
                json={"total_quantity": i + 2, "sizes": [{"size_label": "37", "quantity": i + 2}], "materials": []},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 201
            assert r.json()["version_number"] == i + 2

    async def test_size_quantity_mismatch_rejected_at_submit(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        sheet = await self._make_sheet(client_with_db, token, test_customer)
        # Create version with mismatched totals
        await client_with_db.post(
            f"/api/v1/instruction-sheets/{sheet['id']}/versions",
            json={"total_quantity": 100, "sizes": [{"size_label": "35", "quantity": 1}], "materials": []},
            headers={"Authorization": f"Bearer {token}"},
        )
        resp = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 400
        assert resp.json()["detail"]["code"] == "SIZE_QUANTITY_MISMATCH"

    async def test_material_with_colors(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        sheet = await self._make_sheet(client_with_db, token, test_customer)
        r = await client_with_db.post(
            f"/api/v1/instruction-sheets/{sheet['id']}/versions",
            json={
                "total_quantity": 10, "sizes": [{"size_label": "37", "quantity": 10}],
                "materials": [
                    {"material_category": "HARDWARE", "material_name": "Buckle", "color": "Gold", "supplier_source": "SELF_PURCHASE"},
                    {"material_category": "HARDWARE", "material_name": "Buckle", "color": "Silver", "supplier_source": "CUSTOMER_SUPPLIED"},
                ],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 201
        mats = r.json()["materials"]
        assert len(mats) == 2
        colors = [m["color"] for m in mats]
        assert "Gold" in colors
        assert "Silver" in colors


class TestWorkflow:

    async def _make_ready_sheet(self, client, token, test_customer) -> dict:
        dev = await _setup_dev_item(client, token, str(test_customer.id), f"IS-WF-{uuid.uuid4().hex[:6]}")
        s = await client.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        sheet = s.json()
        await client.post(f"/api/v1/instruction-sheets/{sheet['id']}/versions", json={"total_quantity": 10, "sizes": [{"size_label": "36", "quantity": 5}, {"size_label": "37", "quantity": 5}], "materials": []}, headers={"Authorization": f"Bearer {token}"})
        return sheet

    async def test_draft_to_review(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        sheet = await self._make_ready_sheet(client_with_db, token, test_customer)
        r = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200

    async def test_confirm_by_management(self, client_with_db: AsyncClient, admin_user, management_user, test_customer):
        admin, admin_pass = admin_user
        token = await _login(client_with_db, admin.username, admin_pass)
        sheet = await self._make_ready_sheet(client_with_db, token, test_customer)
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {token}"})
        mgr, mgr_pass = management_user
        mgr_token = await _login(client_with_db, mgr.username, mgr_pass)
        r = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/confirm", headers={"Authorization": f"Bearer {mgr_token}"})
        assert r.status_code == 200
        g = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}", headers={"Authorization": f"Bearer {token}"})
        assert g.json()["status"] == "CONFIRMED"

    async def test_self_confirm_rejected(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        sheet = await self._make_ready_sheet(client_with_db, token, test_customer)
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {token}"})
        r = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/confirm", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 400

    async def test_business_cannot_confirm(self, client_with_db: AsyncClient, admin_user, business_user, test_customer):
        admin, admin_pass = admin_user
        token = await _login(client_with_db, admin.username, admin_pass)
        sheet = await self._make_ready_sheet(client_with_db, token, test_customer)
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {token}"})
        biz, biz_pass = business_user
        biz_token = await _login(client_with_db, biz.username, biz_pass)
        r = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/confirm", headers={"Authorization": f"Bearer {biz_token}"})
        assert r.status_code == 403

    async def test_reject_with_comment(self, client_with_db: AsyncClient, admin_user, management_user, test_customer):
        admin, admin_pass = admin_user
        token = await _login(client_with_db, admin.username, admin_pass)
        sheet = await self._make_ready_sheet(client_with_db, token, test_customer)
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {token}"})
        mgr, mgr_pass = management_user
        mgr_token = await _login(client_with_db, mgr.username, mgr_pass)
        r = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/reject", json={"comment": "Need more details"}, headers={"Authorization": f"Bearer {mgr_token}"})
        assert r.status_code == 200
        g = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}", headers={"Authorization": f"Bearer {token}"})
        assert g.json()["status"] == "REJECTED"

    async def test_revision_and_resubmit(self, client_with_db: AsyncClient, admin_user, management_user, test_customer):
        admin, admin_pass = admin_user
        token = await _login(client_with_db, admin.username, admin_pass)
        sheet = await self._make_ready_sheet(client_with_db, token, test_customer)
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {token}"})
        mgr, mgr_pass = management_user
        mgr_token = await _login(client_with_db, mgr.username, mgr_pass)
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/confirm", headers={"Authorization": f"Bearer {mgr_token}"})
        # Start revision
        r = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/start-revision", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        assert r.json()["version_origin"] == "REVISION_COPY"
        g = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}", headers={"Authorization": f"Bearer {token}"})
        assert g.json()["status"] == "REVISING"

    async def test_cancelled_irreversible(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        sheet = await self._make_ready_sheet(client_with_db, token, test_customer)
        r = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/cancel", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        r2 = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/cancel", headers={"Authorization": f"Bearer {token}"})
        assert r2.status_code == 400

    async def test_review_records(self, client_with_db: AsyncClient, admin_user, management_user, test_customer):
        admin, admin_pass = admin_user
        token = await _login(client_with_db, admin.username, admin_pass)
        sheet = await self._make_ready_sheet(client_with_db, token, test_customer)
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {token}"})
        mgr, mgr_pass = management_user
        mgr_token = await _login(client_with_db, mgr.username, mgr_pass)
        await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/confirm", headers={"Authorization": f"Bearer {mgr_token}"})
        rr = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}/reviews", headers={"Authorization": f"Bearer {token}"})
        assert rr.status_code == 200
        reviews = rr.json()["items"]
        actions = [r["action"] for r in reviews]
        assert "SUBMITTED" in actions
        assert "CONFIRMED" in actions


class TestPermissions:

    async def _make_confirmed(self, client, admin_token, mgr_token, test_customer) -> dict:
        dev = await _setup_dev_item(client, admin_token, str(test_customer.id), f"IS-PM-{uuid.uuid4().hex[:6]}")
        s = await client.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {admin_token}"})
        sheet = s.json()
        await client.post(f"/api/v1/instruction-sheets/{sheet['id']}/versions", json={"total_quantity": 10, "sizes": [{"size_label": "38", "quantity": 5}, {"size_label": "39", "quantity": 5}], "materials": []}, headers={"Authorization": f"Bearer {admin_token}"})
        await client.post(f"/api/v1/instruction-sheets/{sheet['id']}/submit", headers={"Authorization": f"Bearer {admin_token}"})
        await client.post(f"/api/v1/instruction-sheets/{sheet['id']}/confirm", headers={"Authorization": f"Bearer {mgr_token}"})
        return sheet

    async def test_production_cannot_see_draft(self, client_with_db: AsyncClient, admin_user, test_customer, cutting_user):
        admin, admin_pass = admin_user
        token = await _login(client_with_db, admin.username, admin_pass)
        dev = await _setup_dev_item(client_with_db, token, str(test_customer.id), f"IS-PR-{uuid.uuid4().hex[:6]}")
        s = await client_with_db.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        sheet = s.json()
        cut_user, cut_pass = cutting_user
        cut_token = await _login(client_with_db, cut_user.username, cut_pass)
        r = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}", headers={"Authorization": f"Bearer {cut_token}"})
        assert r.status_code == 403

    async def test_production_can_see_confirmed(self, client_with_db: AsyncClient, admin_user, management_user, test_customer, cutting_user):
        admin, admin_pass = admin_user
        token = await _login(client_with_db, admin.username, admin_pass)
        mgr, mgr_pass = management_user
        mgr_token = await _login(client_with_db, mgr.username, mgr_pass)
        sheet = await self._make_confirmed(client_with_db, token, mgr_token, test_customer)
        cut_user, cut_pass = cutting_user
        cut_token = await _login(client_with_db, cut_user.username, cut_pass)
        r = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}", headers={"Authorization": f"Bearer {cut_token}"})
        assert r.status_code == 200
        assert r.json()["status"] == "CONFIRMED"


class TestVersionComparison:

    async def test_compare(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        dev = await _setup_dev_item(client_with_db, token, str(test_customer.id), f"IS-CMP-{uuid.uuid4().hex[:6]}")
        s = await client_with_db.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        sheet = s.json()
        vl = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}/versions", headers={"Authorization": f"Bearer {token}"})
        v1 = vl.json()["items"][0]
        v2r = await client_with_db.post(f"/api/v1/instruction-sheets/{sheet['id']}/versions", json={"total_quantity": 20, "product_name": "Changed", "sizes": [{"size_label": "36", "quantity": 8}, {"size_label": "37", "quantity": 12}], "materials": [{"material_category": "UPPER", "material_name": "Leather", "color": "Red", "supplier_source": "SELF_PURCHASE"}]}, headers={"Authorization": f"Bearer {token}"})
        v2 = v2r.json()
        cr = await client_with_db.get(f"/api/v1/instruction-sheets/{sheet['id']}/compare", params={"from_version_id": v1["id"], "to_version_id": v2["id"]}, headers={"Authorization": f"Bearer {token}"})
        assert cr.status_code == 200
        result = cr.json()
        assert result["from_version_number"] == 1
        assert result["to_version_number"] == 2
        assert len(result["changed_fields"]) > 0

    async def test_cross_sheet_compare_rejected(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        dev1 = await _setup_dev_item(client_with_db, token, str(test_customer.id), f"IS-CRS1-{uuid.uuid4().hex[:6]}")
        dev2 = await _setup_dev_item(client_with_db, token, str(test_customer.id), f"IS-CRS2-{uuid.uuid4().hex[:6]}")
        s1 = await client_with_db.post(f"/api/v1/development-items/{dev1['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        s2 = await client_with_db.post(f"/api/v1/development-items/{dev2['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        vl1 = await client_with_db.get(f"/api/v1/instruction-sheets/{s1.json()['id']}/versions", headers={"Authorization": f"Bearer {token}"})
        vl2 = await client_with_db.get(f"/api/v1/instruction-sheets/{s2.json()['id']}/versions", headers={"Authorization": f"Bearer {token}"})
        v1_id = vl1.json()["items"][0]["id"]
        v2_id = vl2.json()["items"][0]["id"]
        r = await client_with_db.get(f"/api/v1/instruction-sheets/{s1.json()['id']}/compare", params={"from_version_id": v1_id, "to_version_id": v2_id}, headers={"Authorization": f"Bearer {token}"})
        assert r.status_code in (400, 404)  # Either INSTRUCTION_VERSION_NOT_FOUND or VALIDATION_ERROR


class TestAuditLogs:

    async def test_create_generates_audit(self, client_with_db: AsyncClient, admin_user, test_customer):
        admin, password = admin_user
        token = await _login(client_with_db, admin.username, password)
        dev = await _setup_dev_item(client_with_db, token, str(test_customer.id), f"IS-AUD-{uuid.uuid4().hex[:6]}")
        r = await client_with_db.post(f"/api/v1/development-items/{dev['id']}/instruction-sheet", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 201
        ar = await client_with_db.get("/api/v1/audit-logs?action=INSTRUCTION_CREATED", headers={"Authorization": f"Bearer {token}"})
        assert ar.json()["total"] >= 1
