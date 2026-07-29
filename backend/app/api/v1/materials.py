"""Material, supplier, demand, order, and arrival API endpoints."""

import math, uuid
from datetime import datetime
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.permissions import get_current_active_user
from app.db.session import get_db
from app.models.material import Material, MaterialDemand, MaterialDemandBatch, MaterialOrder, MaterialOrderItem
from app.models.material_arrival import MaterialArrival, MaterialArrivalBatch, OutsoleArrival, OutsoleCase, OutsoleMold
from app.models.supplier import Supplier, SupplierType
from app.models.user import User, UserRole
from app.services.material_demand import MaterialDemandService

router = APIRouter(tags=["materials"])

MATERIAL_ROLES = {UserRole.ADMIN, UserRole.MATERIAL}
SENSITIVE_ROLES = {UserRole.ADMIN, UserRole.MANAGEMENT, UserRole.BUSINESS, UserRole.MATERIAL}

def _ip(req): return (req.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or (req.client.host if req.client else None)
def _ua(req): return req.headers.get("User-Agent")

# ============ Suppliers ============

@router.get("/suppliers")
async def list_suppliers(page=Query(1, ge=1), page_size=Query(20, ge=1, le=100), keyword=Query(None), supplier_type=Query(None), is_active=Query(None), db=Depends(get_db), cu=Depends(get_current_active_user)):
    items, total = await MaterialDemandService.list_suppliers(db, page=page, page_size=page_size, keyword=keyword, supplier_type=supplier_type, is_active=is_active)
    show_sensitive = cu.role in SENSITIVE_ROLES
    r = []
    for s in items:
        d = {"id": str(s.id), "supplier_code": s.supplier_code, "name": s.name, "supplier_type": s.supplier_type.value, "is_active": s.is_active, "created_at": s.created_at.isoformat() if s.created_at else None}
        if show_sensitive: d.update({"contact_name": s.contact_name, "contact_phone": s.contact_phone, "contact_email": s.contact_email, "address": s.address, "notes": s.notes})
        r.append(d)
    return {"items": r, "total": total, "page": page, "page_size": page_size, "total_pages": max(1, math.ceil(total / page_size))}

@router.post("/suppliers", status_code=201)
async def create_supplier(body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in MATERIAL_ROLES:
        raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    s = await MaterialDemandService.create_supplier(db, supplier_code=body["supplier_code"], name=body["name"], supplier_type=SupplierType(body.get("supplier_type", "MATERIAL")), contact_name=body.get("contact_name"), contact_phone=body.get("contact_phone"), contact_email=body.get("contact_email"), address=body.get("address"), notes=body.get("notes"), created_by=cu.id)
    await db.commit()
    return {"id": str(s.id), "supplier_code": s.supplier_code, "name": s.name, "supplier_type": s.supplier_type.value, "is_active": s.is_active}

# ============ Materials ============

@router.get("/materials")
async def list_materials(page=Query(1, ge=1), page_size=Query(20, ge=1, le=100), keyword=Query(None), material_category=Query(None), is_active=Query(None), db=Depends(get_db), cu=Depends(get_current_active_user)):
    items, total = await MaterialDemandService.list_materials(db, page=page, page_size=page_size, keyword=keyword, material_category=material_category, is_active=is_active)
    r = [{"id": str(m.id), "material_code": m.material_code, "name": m.name, "material_category": m.material_category.value, "default_unit": m.default_unit, "specification": m.specification, "is_active": m.is_active, "created_at": m.created_at.isoformat() if m.created_at else None} for m in items]
    return {"items": r, "total": total, "page": page, "page_size": page_size, "total_pages": max(1, math.ceil(total / page_size))}

@router.post("/materials", status_code=201)
async def create_material(body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in MATERIAL_ROLES: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    from app.models.instruction_material_requirement import MaterialCategory as MC
    m = await MaterialDemandService.create_material(db, material_code=body["material_code"], name=body["name"], material_category=MC(body.get("material_category", "OTHER")), default_unit=body.get("default_unit"), default_supplier_id=uuid.UUID(body["default_supplier_id"]) if body.get("default_supplier_id") else None, specification=body.get("specification"), notes=body.get("notes"), created_by=cu.id)
    await db.commit()
    return {"id": str(m.id), "material_code": m.material_code, "name": m.name}

# ============ Demand Generation ============

@router.post("/instruction-sheets/{instruction_id}/material-demands/generate", status_code=201)
async def generate_demands(instruction_id: uuid.UUID, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in {UserRole.ADMIN, UserRole.MATERIAL}: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    batch, demands = await MaterialDemandService.generate_demands(db, instruction_id, actor_user_id=cu.id, ip_address=_ip(req), user_agent=_ua(req))
    await db.commit()
    items = []
    for d in demands:
        _, computed = await MaterialDemandService.get_demand_with_arrivals(db, d.id)
        items.append(MaterialDemandService.demand_to_dict(d, computed))
    return {"batch_id": str(batch.id), "instruction_sheet_id": str(instruction_id), "status": batch.status, "demands": items, "total": len(items)}

@router.get("/instruction-sheets/{instruction_id}/material-demands")
async def get_demands(instruction_id: uuid.UUID, db=Depends(get_db), cu=Depends(get_current_active_user)):
    batch = await MaterialDemandService.get_batch(db, instruction_id)
    if not batch: return {"batch_id": None, "demands": [], "total": 0}
    demands = await MaterialDemandService.get_demands(db, batch.id)
    items = []
    for d in demands:
        _, c = await MaterialDemandService.get_demand_with_arrivals(db, d.id)
        items.append(MaterialDemandService.demand_to_dict(d, c))
    return {"batch_id": str(batch.id), "status": batch.status, "demands": items, "total": len(items)}

# ============ Orders ============

@router.get("/material-orders")
async def list_orders(page=Query(1, ge=1), page_size=Query(20, ge=1, le=100), status=Query(None), supplier_id=Query(None), db=Depends(get_db), cu=Depends(get_current_active_user)):
    items, total = await MaterialDemandService.list_orders(db, page=page, page_size=page_size, status=status, supplier_id=supplier_id)
    r = [{"id": str(o.id), "order_no": o.order_no, "supplier_id": str(o.supplier_id) if o.supplier_id else None, "status": o.status, "expected_date": o.expected_date.isoformat() if o.expected_date else None, "notes": o.notes, "created_at": o.created_at.isoformat() if o.created_at else None} for o in items]
    return {"items": r, "total": total, "page": page, "page_size": page_size, "total_pages": max(1, math.ceil(total / page_size))}

@router.post("/material-orders", status_code=201)
async def create_order(body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in MATERIAL_ROLES: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    ed = datetime.fromisoformat(body["expected_date"]) if body.get("expected_date") else None
    o = await MaterialDemandService.create_order(db, supplier_id=uuid.UUID(body["supplier_id"]) if body.get("supplier_id") else None, expected_date=ed, notes=body.get("notes"), created_by=cu.id, ip_address=_ip(req), user_agent=_ua(req))
    await db.commit()
    return {"id": str(o.id), "order_no": o.order_no, "status": o.status}

@router.post("/material-orders/{order_id}/items", status_code=201)
async def add_order_item(order_id: uuid.UUID, body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in MATERIAL_ROLES: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    item = await MaterialDemandService.add_order_item(db, order_id, uuid.UUID(body["material_demand_id"]), body["ordered_quantity"], unit=body.get("unit"), notes=body.get("notes"))
    await db.commit()
    return {"id": str(item.id), "material_demand_id": str(item.material_demand_id), "ordered_quantity": float(item.ordered_quantity)}

# ============ Arrivals ============

@router.post("/material-arrivals", status_code=201)
async def create_arrival(body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in MATERIAL_ROLES: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    arr = await MaterialDemandService.create_arrival(db, material_order_id=uuid.UUID(body["material_order_id"]) if body.get("material_order_id") else None, supplier_id=uuid.UUID(body["supplier_id"]) if body.get("supplier_id") else None, arrival_date=datetime.fromisoformat(body["arrival_date"]) if body.get("arrival_date") else None, source_type=body.get("source_type", "PURCHASE_ORDER"), notes=body.get("notes"), received_by=cu.id)
    await db.commit()
    return {"id": str(arr.id), "arrival_no": arr.arrival_no}

@router.post("/material-arrivals/{arrival_id}/batches", status_code=201)
async def add_arrival_batch(arrival_id: uuid.UUID, body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in MATERIAL_ROLES: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    batch = await MaterialDemandService.add_arrival_batch(db, arrival_id, uuid.UUID(body["material_demand_id"]), body["quantity"], color=body.get("color"), batch_no=body.get("batch_no"), specification=body.get("specification"), unit=body.get("unit"), notes=body.get("notes"), created_by=cu.id)
    await db.commit()
    return {"id": str(batch.id), "quantity": float(batch.quantity), "color": batch.color, "batch_no": batch.batch_no}

@router.post("/material-arrivals/{arrival_id}/void")
async def void_arrival(arrival_id: uuid.UUID, body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in {UserRole.ADMIN, UserRole.MATERIAL}: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    await MaterialDemandService.void_arrival(db, arrival_id, void_reason=body.get("void_reason"), voided_by=cu.id)
    await db.commit()
    return {"code": 200, "message": "已作废"}

# ============ Outsole ============

@router.get("/outsole-cases/{case_id}")
async def get_outsole_case(case_id: uuid.UUID, db=Depends(get_db), cu=Depends(get_current_active_user)):
    c = await MaterialDemandService.get_outsole_case(db, case_id)
    arrivals = await db.execute(select(OutsoleArrival).where(OutsoleArrival.outsole_case_id == case_id, OutsoleArrival.voided_at.is_(None)))
    arr_list = arrivals.scalars().all()
    total_arrived = float(sum(a.quantity for a in arr_list))
    return {"id": str(c.id), "instruction_sheet_id": str(c.instruction_sheet_id), "source_type": c.source_type, "supplier_id": str(c.supplier_id) if c.supplier_id else None, "required_quantity": c.required_quantity, "status": c.status, "total_arrived": total_arrived, "arrivals": [{"id": str(a.id), "batch_no": a.batch_no, "size_label": a.size_label, "color": a.color, "quantity": float(a.quantity)} for a in arr_list]}

@router.post("/outsole-cases/{case_id}/arrivals", status_code=201)
async def add_outsole_arrival(case_id: uuid.UUID, body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in {UserRole.ADMIN, UserRole.MATERIAL}: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    a = await MaterialDemandService.add_outsole_arrival(db, case_id, body["quantity"], batch_no=body.get("batch_no"), size_label=body.get("size_label"), color=body.get("color"), notes=body.get("notes"), received_by=cu.id)
    await db.commit()
    return {"id": str(a.id), "quantity": float(a.quantity)}

@router.post("/outsole-arrivals/{arrival_id}/void")
async def void_outsole_arrival(arrival_id: uuid.UUID, body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in {UserRole.ADMIN, UserRole.MATERIAL}: raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    await MaterialDemandService.void_outsole_arrival(db, arrival_id, void_reason=body.get("void_reason"), voided_by=cu.id)
    await db.commit()
    return {"code": 200, "message": "已作废"}

from fastapi import HTTPException
