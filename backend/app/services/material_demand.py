"""Material demand, ordering, and arrival services."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import func, select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.instruction_material_requirement import (
    CATEGORY_LABELS,
    SUPPLIER_SOURCE_LABELS,
    InstructionMaterialRequirement,
    MaterialCategory,
    SupplierSource,
)
from app.models.instruction_sheet import InstructionSheet, InstructionStatus
from app.models.instruction_version import InstructionVersion
from app.models.material import (
    DemandStatus,
    Material,
    MaterialDemand,
    MaterialDemandBatch,
    MaterialOrder,
    MaterialOrderItem,
)
from app.models.material_arrival import (
    MaterialArrival,
    MaterialArrivalBatch,
    OutsoleArrival,
    OutsoleCase,
    OutsoleMold,
)
from app.models.supplier import Supplier
from app.models.user import User


def _gen_order_no(kind: str = "PO") -> str:
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    short = uuid.uuid4().hex[:6].upper()
    return f"{kind}-{today}-{short}"


class MaterialDemandService:
    """Handles material demand generation, ordering, and arrivals."""

    # ============ Suppliers ============

    @staticmethod
    async def list_suppliers(db: AsyncSession, *, page=1, page_size=20, keyword=None, supplier_type=None, is_active=None):
        filters = [Supplier.deleted_at.is_(None)]
        if keyword:
            like = f"%{keyword}%"
            filters.append(Supplier.name.ilike(like) | Supplier.supplier_code.ilike(like))
        if supplier_type:
            filters.append(Supplier.supplier_type == supplier_type)
        if is_active is not None:
            filters.append(Supplier.is_active == is_active)
        count_q = select(func.count()).select_from(Supplier).where(*filters)
        total = (await db.execute(count_q)).scalar() or 0
        q = select(Supplier).where(*filters).order_by(Supplier.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        items = (await db.execute(q)).scalars().all()
        return items, total

    @staticmethod
    async def create_supplier(db, *, supplier_code, name, supplier_type, contact_name=None, contact_phone=None, contact_email=None, address=None, notes=None, is_active=True, created_by=None):
        from app.services.audit import AuditService
        code = supplier_code.strip().upper()
        if " " in code:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "VALIDATION_ERROR", "message": "供应商代码不能包含空格", "details": None})
        dup = await db.execute(select(Supplier).where(Supplier.supplier_code == code, Supplier.deleted_at.is_(None)))
        if dup.scalar_one_or_none():
            raise HTTPException(status.HTTP_409_CONFLICT, detail={"code": "DUPLICATE_SUPPLIER", "message": "供应商代码已存在", "details": None})
        s = Supplier(supplier_code=code, name=name.strip(), supplier_type=supplier_type, contact_name=contact_name, contact_phone=contact_phone, contact_email=contact_email, address=address, notes=notes, is_active=is_active, created_by=created_by, updated_by=created_by)
        db.add(s)
        await db.flush()
        await AuditService.log(db, action="SUPPLIER_CREATED", summary=f"创建供应商：{code}", actor_user_id=created_by, resource_type="supplier", resource_id=str(s.id))
        return s

    # ============ Materials ============

    @staticmethod
    async def list_materials(db, *, page=1, page_size=20, keyword=None, material_category=None, is_active=None):
        filters = [Material.deleted_at.is_(None)]
        if keyword:
            like = f"%{keyword}%"
            filters.append(Material.name.ilike(like) | Material.material_code.ilike(like))
        if material_category:
            filters.append(Material.material_category == material_category)
        if is_active is not None:
            filters.append(Material.is_active == is_active)
        count_q = select(func.count()).select_from(Material).where(*filters)
        total = (await db.execute(count_q)).scalar() or 0
        q = select(Material).where(*filters).order_by(Material.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        items = (await db.execute(q)).scalars().all()
        return items, total

    @staticmethod
    async def create_material(db, *, material_code, name, material_category, **kwargs):
        from app.services.audit import AuditService
        code = material_code.strip().upper()
        dup = await db.execute(select(Material).where(Material.material_code == code, Material.deleted_at.is_(None)))
        if dup.scalar_one_or_none():
            raise HTTPException(status.HTTP_409_CONFLICT, detail={"code": "DUPLICATE_MATERIAL", "message": "材料代码已存在", "details": None})
        m = Material(material_code=code, name=name.strip(), material_category=material_category, created_by=kwargs.get("created_by"), updated_by=kwargs.get("created_by"), default_unit=kwargs.get("default_unit"), default_supplier_id=kwargs.get("default_supplier_id"), specification=kwargs.get("specification"), notes=kwargs.get("notes"), is_active=kwargs.get("is_active", True))
        db.add(m)
        await db.flush()
        await AuditService.log(db, action="MATERIAL_CREATED", summary=f"创建材料：{code}", actor_user_id=kwargs.get("created_by"), resource_type="material", resource_id=str(m.id))
        return m

    # ============ Demand Generation ============

    @staticmethod
    async def generate_demands(db, sheet_id: uuid.UUID, *, actor_user_id=None, ip_address=None, user_agent=None):
        from app.services.audit import AuditService

        # Load sheet
        sheet_res = await db.execute(select(InstructionSheet).where(InstructionSheet.id == sheet_id, InstructionSheet.deleted_at.is_(None)))
        sheet = sheet_res.scalar_one_or_none()
        if not sheet:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "INSTRUCTION_NOT_FOUND", "message": "指令单不存在", "details": None})
        if not sheet.confirmed_version_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "NOT_CONFIRMED", "message": "指令单未确认，无法生成材料需求", "details": None})

        conf_ver_id = sheet.confirmed_version_id

        # Check if batch already exists for this confirmed version
        existing = await db.execute(select(MaterialDemandBatch).where(MaterialDemandBatch.instruction_version_id == conf_ver_id))
        existing_batch = existing.scalar_one_or_none()
        if existing_batch and existing_batch.status == "ACTIVE":
            # Idempotent: return existing batch
            demands = await db.execute(select(MaterialDemand).where(MaterialDemand.demand_batch_id == existing_batch.id).order_by(MaterialDemand.sort_order))
            return existing_batch, demands.scalars().all()

        # Supersede old ACTIVE batches for this instruction sheet
        old_actives = await db.execute(
            select(MaterialDemandBatch).where(
                MaterialDemandBatch.instruction_sheet_id == sheet_id,
                MaterialDemandBatch.status == "ACTIVE",
            )
        )
        now = datetime.now(timezone.utc)
        for old_batch in old_actives.scalars().all():
            old_batch.status = "SUPERSEDED"
            old_batch.superseded_at = now

        # Create new batch
        batch = MaterialDemandBatch(
            instruction_sheet_id=sheet_id,
            instruction_version_id=conf_ver_id,
            status="ACTIVE",
            generated_by=actor_user_id,
            generated_at=now,
        )
        db.add(batch)
        await db.flush()

        # Update old batches to point to new batch
        old_actives2 = await db.execute(
            select(MaterialDemandBatch).where(
                MaterialDemandBatch.instruction_sheet_id == sheet_id,
                MaterialDemandBatch.status == "SUPERSEDED",
                MaterialDemandBatch.id != batch.id,
            )
        )
        for ob in old_actives2.scalars().all():
            ob.superseded_by_batch_id = batch.id

        # Load instruction version material requirements
        reqs = await db.execute(
            select(InstructionMaterialRequirement)
            .where(InstructionMaterialRequirement.instruction_version_id == conf_ver_id)
            .order_by(InstructionMaterialRequirement.sort_order)
        )
        requirements = reqs.scalars().all()

        demands = []
        for i, req in enumerate(requirements):
            # Try to find matching material in catalog
            mat_id = None
            mat_res = await db.execute(select(Material).where(Material.name.ilike(req.material_name), Material.deleted_at.is_(None)).limit(1))
            mat = mat_res.scalar_one_or_none()
            if mat:
                mat_id = mat.id

            # Try to find matching supplier
            sup_id = None
            if req.supplier_name:
                sup_res = await db.execute(select(Supplier).where(Supplier.name.ilike(req.supplier_name), Supplier.deleted_at.is_(None), Supplier.is_active.is_(True)).limit(1))
                sup = sup_res.scalar_one_or_none()
                if sup:
                    sup_id = sup.id

            status_val = "NOT_REQUIRED" if (req.required_quantity or 0) == 0 else "NOT_ORDERED"
            if req.customer_supplied:
                status_val = "NOT_ORDERED"

            d = MaterialDemand(
                demand_batch_id=batch.id,
                source_requirement_id=req.id,
                material_id=mat_id,
                material_category=req.material_category,
                material_name_snapshot=req.material_name,
                color_snapshot=req.color,
                specification_snapshot=req.specification,
                supplier_source=req.supplier_source,
                nominated_supplier_name=req.supplier_name if req.supplier_source in (SupplierSource.CUSTOMER_NOMINATED, SupplierSource.CUSTOMER_SUPPLIED) else None,
                supplier_id=sup_id,
                unit=req.unit,
                required_quantity=Decimal(str(req.required_quantity or 0)),
                status=status_val,
                notes=req.notes,
                sort_order=i,
            )
            db.add(d)
            demands.append(d)

        # Generate outsole case if there are OUTSOLE materials or outsole fields on the version
        ver_res = await db.execute(select(InstructionVersion).where(InstructionVersion.id == conf_ver_id))
        version = ver_res.scalar_one()
        has_outsole = any(r.material_category == MaterialCategory.OUTSOLE for r in requirements) or version.outsole_source_type is not None
        if has_outsole:
            existing_oc = await db.execute(select(OutsoleCase).where(OutsoleCase.instruction_version_id == conf_ver_id))
            if not existing_oc.scalar_one_or_none():
                oc = OutsoleCase(
                    instruction_sheet_id=sheet_id,
                    instruction_version_id=conf_ver_id,
                    demand_batch_id=batch.id,
                    source_type=version.outsole_source_type.value if version.outsole_source_type else "UNDECIDED",
                    supplier_name_snapshot=version.outsole_supplier_name,
                    required_quantity=version.total_quantity,
                    status="UNDECIDED",
                    notes=version.outsole_mold_notes,
                    created_by=actor_user_id,
                )
                db.add(oc)

        await db.flush()

        await AuditService.log(db, action="MATERIAL_DEMANDS_GENERATED", summary=f"生成材料需求批次：指令单{sheet.instruction_no}，共{len(demands)}项", actor_user_id=actor_user_id, resource_type="material_demand_batch", resource_id=str(batch.id), ip_address=ip_address, user_agent=user_agent)

        return batch, demands

    # ============ Demand Queries ============

    @staticmethod
    async def get_batch(db, sheet_id: uuid.UUID) -> MaterialDemandBatch | None:
        result = await db.execute(select(MaterialDemandBatch).where(MaterialDemandBatch.instruction_sheet_id == sheet_id, MaterialDemandBatch.status == "ACTIVE"))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_demands(db, batch_id: uuid.UUID) -> Sequence[MaterialDemand]:
        result = await db.execute(select(MaterialDemand).where(MaterialDemand.demand_batch_id == batch_id).order_by(MaterialDemand.sort_order))
        return result.scalars().all()

    @staticmethod
    async def get_demand_with_arrivals(db, demand_id: uuid.UUID):
        """Get demand with computed received/shortage."""
        d_result = await db.execute(select(MaterialDemand).where(MaterialDemand.id == demand_id))
        demand = d_result.scalar_one_or_none()
        if not demand:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "DEMAND_NOT_FOUND", "message": "材料需求不存在", "details": None})

        # Sum effective arrivals (non-voided)
        q = select(func.coalesce(func.sum(MaterialArrivalBatch.quantity), 0)).where(
            MaterialArrivalBatch.material_demand_id == demand_id
        )
        # Exclude voided arrivals
        voided = select(MaterialArrival.id).where(MaterialArrival.voided_at.isnot(None)).subquery()
        q = q.where(MaterialArrivalBatch.material_arrival_id.not_in(select(voided.c.id)))

        total = (await db.execute(q)).scalar() or Decimal("0")
        received = Decimal(str(total))
        shortage = max(demand.required_quantity - received, Decimal("0"))
        surplus = max(received - demand.required_quantity, Decimal("0"))

        # Determine status based on computed values
        computed_status = demand.status
        if received >= demand.required_quantity and demand.required_quantity > 0:
            computed_status = "READY"
        elif received > 0:
            computed_status = "PARTIAL"
        elif demand.status == "READY" and received < demand.required_quantity:
            computed_status = "PARTIAL"

        return demand, {
            "received_quantity": float(received),
            "shortage_quantity": float(shortage),
            "surplus_quantity": float(surplus),
            "computed_status": computed_status,
        }

    @staticmethod
    def demand_to_dict(demand: MaterialDemand, computed: dict | None = None) -> dict:
        c = computed or {}
        return {
            "id": str(demand.id),
            "demand_batch_id": str(demand.demand_batch_id),
            "source_requirement_id": str(demand.source_requirement_id) if demand.source_requirement_id else None,
            "material_id": str(demand.material_id) if demand.material_id else None,
            "material_category": demand.material_category.value,
            "material_category_label": CATEGORY_LABELS.get(demand.material_category, demand.material_category.value),
            "material_name_snapshot": demand.material_name_snapshot,
            "color_snapshot": demand.color_snapshot,
            "specification_snapshot": demand.specification_snapshot,
            "supplier_source": demand.supplier_source.value,
            "supplier_source_label": SUPPLIER_SOURCE_LABELS.get(demand.supplier_source, demand.supplier_source.value),
            "nominated_supplier_name": demand.nominated_supplier_name,
            "supplier_id": str(demand.supplier_id) if demand.supplier_id else None,
            "unit": demand.unit,
            "required_quantity": float(demand.required_quantity) if demand.required_quantity else 0,
            "received_quantity": c.get("received_quantity", 0),
            "shortage_quantity": c.get("shortage_quantity", 0),
            "surplus_quantity": c.get("surplus_quantity", 0),
            "status": c.get("computed_status", demand.status),
            "notes": demand.notes,
            "sort_order": demand.sort_order,
        }

    # ============ Orders ============

    @staticmethod
    async def create_order(db, *, supplier_id=None, expected_date=None, notes=None, created_by=None, ip_address=None, user_agent=None):
        from app.services.audit import AuditService
        if supplier_id:
            sup = await db.execute(select(Supplier).where(Supplier.id == supplier_id, Supplier.deleted_at.is_(None)))
            s = sup.scalar_one_or_none()
            if not s:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "SUPPLIER_NOT_FOUND", "message": "供应商不存在", "details": None})
            if not s.is_active:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "SUPPLIER_INACTIVE", "message": "供应商已停用", "details": None})

        for _ in range(5):
            order_no = _gen_order_no("PO")
            d = await db.execute(select(MaterialOrder).where(MaterialOrder.order_no == order_no))
            if not d.scalar_one_or_none():
                break

        order = MaterialOrder(order_no=order_no, supplier_id=supplier_id, status="DRAFT", expected_date=expected_date, notes=notes, created_by=created_by, updated_by=created_by)
        db.add(order)
        await db.flush()
        await AuditService.log(db, action="ORDER_CREATED", summary=f"创建订购单：{order_no}", actor_user_id=created_by, resource_type="material_order", resource_id=str(order.id), ip_address=ip_address, user_agent=user_agent)
        return order

    @staticmethod
    async def add_order_item(db, order_id, demand_id, ordered_quantity, unit=None, notes=None):
        demand_res = await db.execute(select(MaterialDemand).where(MaterialDemand.id == demand_id))
        demand = demand_res.scalar_one_or_none()
        if not demand:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "DEMAND_NOT_FOUND", "message": "材料需求不存在", "details": None})
        if demand.supplier_source == SupplierSource.CUSTOMER_SUPPLIED:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "CUSTOMER_SUPPLIED", "message": "客供材料不能加入采购订单", "details": None})

        # Check duplicate
        dup = await db.execute(select(MaterialOrderItem).where(MaterialOrderItem.material_order_id == order_id, MaterialOrderItem.material_demand_id == demand_id))
        if dup.scalar_one_or_none():
            raise HTTPException(status.HTTP_409_CONFLICT, detail={"code": "DUPLICATE_ITEM", "message": "该需求已在此订单中", "details": None})

        item = MaterialOrderItem(material_order_id=order_id, material_demand_id=demand_id, ordered_quantity=Decimal(str(ordered_quantity)), unit=unit or demand.unit, notes=notes)
        db.add(item)
        await db.flush()

        # Update demand status to ORDERED
        if demand.status == "NOT_ORDERED":
            demand.status = "ORDERED"

        return item

    @staticmethod
    async def list_orders(db, *, page=1, page_size=20, status=None, supplier_id=None):
        filters = []
        if status:
            filters.append(MaterialOrder.status == status)
        if supplier_id:
            try: filters.append(MaterialOrder.supplier_id == uuid.UUID(supplier_id))
            except ValueError: pass
        count_q = select(func.count()).select_from(MaterialOrder).where(*filters)
        total = (await db.execute(count_q)).scalar() or 0
        q = select(MaterialOrder).where(*filters).order_by(MaterialOrder.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        items = (await db.execute(q)).scalars().all()
        return items, total

    # ============ Arrivals ============

    @staticmethod
    async def create_arrival(db, *, material_order_id=None, supplier_id=None, arrival_date=None, source_type="PURCHASE_ORDER", notes=None, received_by=None):
        from app.services.audit import AuditService
        for _ in range(5):
            no = _gen_order_no("AR")
            d = await db.execute(select(MaterialArrival).where(MaterialArrival.arrival_no == no))
            if not d.scalar_one_or_none():
                break
        arr = MaterialArrival(arrival_no=no, material_order_id=material_order_id, supplier_id=supplier_id, arrival_date=arrival_date or datetime.now(timezone.utc), source_type=source_type, notes=notes, received_by=received_by)
        db.add(arr)
        await db.flush()
        await AuditService.log(db, action="ARRIVAL_CREATED", summary=f"创建到货单：{no}", actor_user_id=received_by, resource_type="material_arrival", resource_id=str(arr.id))
        return arr

    @staticmethod
    async def add_arrival_batch(db, arrival_id, demand_id, quantity, *, color=None, batch_no=None, specification=None, unit=None, notes=None, created_by=None):
        # Validate arrival exists and not voided
        arr = await db.execute(select(MaterialArrival).where(MaterialArrival.id == arrival_id, MaterialArrival.voided_at.is_(None)))
        if not arr.scalar_one_or_none():
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "ARRIVAL_NOT_FOUND", "message": "到货单不存在或已作废", "details": None})

        # Validate demand
        demand = await db.execute(select(MaterialDemand).where(MaterialDemand.id == demand_id))
        if not demand.scalar_one_or_none():
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "DEMAND_NOT_FOUND", "message": "材料需求不存在", "details": None})

        qty = Decimal(str(quantity))
        if qty <= 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "VALIDATION_ERROR", "message": "到货数量必须大于0", "details": None})

        batch = MaterialArrivalBatch(material_arrival_id=arrival_id, material_demand_id=demand_id, batch_no=batch_no, color=color, specification=specification, quantity=qty, unit=unit, received_at=datetime.now(timezone.utc), notes=notes, created_by=created_by)
        db.add(batch)
        await db.flush()
        return batch

    @staticmethod
    async def void_arrival(db, arrival_id, *, void_reason=None, voided_by=None):
        from app.services.audit import AuditService
        arr = await db.execute(select(MaterialArrival).where(MaterialArrival.id == arrival_id))
        a = arr.scalar_one_or_none()
        if not a:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "ARRIVAL_NOT_FOUND", "message": "到货单不存在", "details": None})
        if a.voided_at:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "ALREADY_VOIDED", "message": "到货单已作废", "details": None})
        if not void_reason or not void_reason.strip():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "VOID_REASON_REQUIRED", "message": "作废必须填写原因", "details": None})
        a.voided_at = datetime.now(timezone.utc)
        a.voided_by = voided_by
        a.void_reason = void_reason.strip()
        await db.flush()
        await AuditService.log(db, action="ARRIVAL_VOIDED", summary=f"作废到货单：{a.arrival_no}", actor_user_id=voided_by, resource_type="material_arrival", resource_id=str(a.id))
        return a

    # ============ Outsole ============

    @staticmethod
    async def get_outsole_case(db, case_id):
        r = await db.execute(select(OutsoleCase).where(OutsoleCase.id == case_id))
        c = r.scalar_one_or_none()
        if not c:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "OUTSOLE_CASE_NOT_FOUND", "message": "大底协同不存在", "details": None})
        return c

    @staticmethod
    async def add_outsole_arrival(db, outsole_case_id, quantity, *, batch_no=None, size_label=None, color=None, notes=None, received_by=None):
        qty = Decimal(str(quantity))
        if qty <= 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "VALIDATION_ERROR", "message": "到货数量必须大于0", "details": None})
        arr = OutsoleArrival(outsole_case_id=outsole_case_id, batch_no=batch_no, size_label=size_label, color=color, quantity=qty, received_at=datetime.now(timezone.utc), notes=notes, received_by=received_by)
        db.add(arr)
        await db.flush()
        return arr

    @staticmethod
    async def void_outsole_arrival(db, arrival_id, *, void_reason=None, voided_by=None):
        arr = await db.execute(select(OutsoleArrival).where(OutsoleArrival.id == arrival_id))
        a = arr.scalar_one_or_none()
        if not a:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "ARRIVAL_NOT_FOUND", "message": "到货记录不存在", "details": None})
        if a.voided_at:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "ALREADY_VOIDED", "message": "已作废", "details": None})
        if not void_reason or not void_reason.strip():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "VOID_REASON_REQUIRED", "message": "作废必须填写原因", "details": None})
        a.voided_at = datetime.now(timezone.utc)
        a.voided_by = voided_by
        a.void_reason = void_reason.strip()
        await db.flush()
        return a
