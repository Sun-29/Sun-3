"""Department task API endpoints."""

import math, uuid
from datetime import datetime
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.permissions import get_current_active_user
from app.db.session import get_db
from app.models.department_task import Department, DepartmentTask, TaskGroup, TaskGroupStatus, TaskProgressEvent, TaskStatus, TASK_STATUS_LABELS, DEPARTMENT_LABELS
from app.models.user import User, UserRole
from app.services.task_service import TaskService

router = APIRouter(tags=["tasks"])

def _ip(req): return (req.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or (req.client.host if req.client else None)
def _ua(req): return req.headers.get("User-Agent")

TASK_ROLES = {UserRole.ADMIN, UserRole.BUSINESS, UserRole.MANAGEMENT}
PROD_ROLES = {UserRole.CUTTING, UserRole.UPPER, UserRole.BOTTOM}

# ============ Generate ============

@router.post("/instruction-sheets/{instruction_id}/tasks/generate", status_code=201)
async def generate_tasks(instruction_id: uuid.UUID, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    if cu.role not in TASK_ROLES:
        from fastapi import HTTPException; raise HTTPException(403, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})
    group, tasks = await TaskService.generate_tasks(db, instruction_id, actor_user_id=cu.id, ip_address=_ip(req), user_agent=_ua(req))
    await db.commit()
    return {"group_id": str(group.id), "status": group.status, "tasks": [TaskService.task_to_dict(t) for t in tasks]}

@router.get("/instruction-sheets/{instruction_id}/tasks")
async def get_tasks(instruction_id: uuid.UUID, db=Depends(get_db), cu=Depends(get_current_active_user)):
    group = await TaskService.get_task_group(db, instruction_id)
    if not group:
        return {"group_id": None, "tasks": [], "status": None}
    tasks = await TaskService.get_tasks(db, group.id)
    return {"group_id": str(group.id), "status": group.status, "revision_warning": group.revision_warning, "tasks": [TaskService.task_to_dict(t) for t in tasks]}

# ============ Status & Progress ============

@router.post("/department-tasks/{task_id}/status")
async def change_task_status(task_id: uuid.UUID, body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    task_res = await db.execute(select(DepartmentTask).where(DepartmentTask.id == task_id))
    task = task_res.scalar_one_or_none()
    if not task: from fastapi import HTTPException; raise HTTPException(404, detail={"code": "DEPARTMENT_TASK_NOT_FOUND", "message": "部门任务不存在", "details": None})

    new_status = body["status"]
    if new_status == TaskStatus.PLANNED.value and cu.role != UserRole.ADMIN:
        from fastapi import HTTPException; raise HTTPException(403, detail={"code": "TASK_REOPEN_FORBIDDEN", "message": "只有系统管理员可以重新打开已完成任务", "details": None})

    task = await TaskService.change_status(db, task, new_status, pause_reason=body.get("pause_reason"), note=body.get("note"), actor_user_id=cu.id)
    await db.commit()
    return TaskService.task_to_dict(task)

@router.post("/department-tasks/{task_id}/progress")
async def update_progress(task_id: uuid.UUID, body: dict, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    task_res = await db.execute(select(DepartmentTask).where(DepartmentTask.id == task_id))
    task = task_res.scalar_one_or_none()
    if not task: from fastapi import HTTPException; raise HTTPException(404, detail={"code": "DEPARTMENT_TASK_NOT_FOUND", "message": "部门任务不存在", "details": None})
    task = await TaskService.update_progress(db, task, int(body["completed_quantity"]), note=body.get("note"), actor_user_id=cu.id)
    await db.commit()
    return TaskService.task_to_dict(task)

@router.post("/department-tasks/{task_id}/refresh-readiness")
async def refresh_readiness(task_id: uuid.UUID, req: Request, db=Depends(get_db), cu=Depends(get_current_active_user)):
    task = await TaskService.refresh_task_readiness(db, task_id, actor_user_id=cu.id)
    await db.commit()
    return TaskService.task_to_dict(task)

@router.get("/department-tasks/{task_id}/events")
async def get_events(task_id: uuid.UUID, db=Depends(get_db), cu=Depends(get_current_active_user)):
    events = await TaskService.get_events(db, task_id)
    return {"items": [{"id": str(e.id), "event_type": e.event_type, "from_status": e.from_status, "to_status": e.to_status, "previous_completed_quantity": e.previous_completed_quantity, "new_completed_quantity": e.new_completed_quantity, "quantity_delta": e.quantity_delta, "note": e.note, "created_at": e.created_at.isoformat() if e.created_at else None} for e in events], "total": len(events)}

# ============ Development Progress ============

@router.get("/development-items/{dev_item_id}/progress")
async def get_development_progress(dev_item_id: uuid.UUID, db=Depends(get_db), cu=Depends(get_current_active_user)):
    return await TaskService.get_development_progress(db, dev_item_id)

# ============ Department Task List ============

@router.get("/department-tasks")
async def list_department_tasks(department: str = Query(None), status: str = Query(None), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db=Depends(get_db), cu=Depends(get_current_active_user)):
    from sqlalchemy import func as sf
    filters = []
    if department: filters.append(DepartmentTask.department == department)
    if status: filters.append(DepartmentTask.status == status)

    # Production users only see their own department
    if cu.role in PROD_ROLES:
        role_dept_map = {UserRole.CUTTING: "CUTTING", UserRole.UPPER: "UPPER", UserRole.BOTTOM: "BOTTOM"}
        dept = role_dept_map.get(cu.role)
        if dept:
            filters.append(DepartmentTask.department == dept)

    count_q = select(sf.count()).select_from(DepartmentTask).where(*filters)
    total = (await db.execute(count_q)).scalar() or 0
    q = select(DepartmentTask).where(*filters).order_by(DepartmentTask.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(q)).scalars().all()
    return {"items": [TaskService.task_to_dict(t) for t in items], "total": total, "page": page, "page_size": page_size, "total_pages": max(1, math.ceil(total / page_size))}

@router.get("/task-groups/{group_id}")
async def get_task_group(group_id: uuid.UUID, db=Depends(get_db), cu=Depends(get_current_active_user)):
    r = await db.execute(select(TaskGroup).where(TaskGroup.id == group_id))
    g = r.scalar_one_or_none()
    if not g: from fastapi import HTTPException; raise HTTPException(404, detail={"code": "TASK_GROUP_NOT_FOUND", "message": "任务组不存在", "details": None})
    tasks = await TaskService.get_tasks(db, g.id)
    return {"id": str(g.id), "status": g.status, "revision_warning": g.revision_warning, "tasks": [TaskService.task_to_dict(t) for t in tasks]}
