"""Department task service: generation, readiness, workflow, progress."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department_task import (
    DEPARTMENT_LABELS,
    Department,
    DepartmentTask,
    MaterialReadiness,
    TaskDependency,
    TaskGroup,
    TaskGroupStatus,
    TaskProgressEvent,
    TaskStatus,
    TASK_STATUS_LABELS,
)
from app.models.instruction_sheet import InstructionSheet, InstructionStatus
from app.models.instruction_version import InstructionVersion
from app.models.material import MaterialDemand, MaterialDemandBatch
from app.models.material_arrival import MaterialArrival, MaterialArrivalBatch, OutsoleCase, OutsoleArrival
from app.models.instruction_material_requirement import MaterialCategory


# Material category to department mapping (centralized, single source of truth)
MATERIAL_DEPT_MAP: dict[str, list[str]] = {
    "UPPER": ["CUTTING", "UPPER"],
    "LINING": ["CUTTING"],
    "INSOLE": ["UPPER", "BOTTOM"],
    "OUTSOLE": ["BOTTOM"],
    "HEEL": ["BOTTOM"],
    "HARDWARE": ["UPPER"],
    "ACCESSORY": ["UPPER"],
    "PACKAGING": ["BOTTOM"],
    "OTHER": [],
}


class TaskService:
    """Handles task group generation, readiness, and workflow."""

    # ============ Generation ============

    @staticmethod
    async def generate_tasks(db: AsyncSession, sheet_id: uuid.UUID, *, actor_user_id=None, ip_address=None, user_agent=None):
        from app.services.audit import AuditService

        sheet_res = await db.execute(select(InstructionSheet).where(InstructionSheet.id == sheet_id, InstructionSheet.deleted_at.is_(None)))
        sheet = sheet_res.scalar_one_or_none()
        if not sheet:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "INSTRUCTION_NOT_FOUND", "message": "指令单不存在", "details": None})
        if not sheet.confirmed_version_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "INSTRUCTION_NOT_CONFIRMED", "message": "指令单未确认", "details": None})

        conf_ver_id = sheet.confirmed_version_id

        # Check if already generated
        existing = await db.execute(select(TaskGroup).where(TaskGroup.instruction_version_id == conf_ver_id))
        existing_group = existing.scalar_one_or_none()
        if existing_group and existing_group.status != TaskGroupStatus.CANCELLED.value:
            tasks = await db.execute(select(DepartmentTask).where(DepartmentTask.task_group_id == existing_group.id).order_by(DepartmentTask.sequence_no))
            return existing_group, tasks.scalars().all()

        # Mark old groups as OUTDATED
        old_actives = await db.execute(
            select(TaskGroup).where(TaskGroup.instruction_sheet_id == sheet_id, TaskGroup.status.in_([TaskGroupStatus.PLANNED.value, TaskGroupStatus.ACTIVE.value]))
        )
        for old in old_actives.scalars().all():
            old.status = TaskGroupStatus.OUTDATED.value
            old.revision_warning = True

        # Load confirmed version
        ver_res = await db.execute(select(InstructionVersion).where(InstructionVersion.id == conf_ver_id))
        version = ver_res.scalar_one()

        # Try to find material demand batch
        batch_res = await db.execute(select(MaterialDemandBatch).where(MaterialDemandBatch.instruction_version_id == conf_ver_id, MaterialDemandBatch.status == "ACTIVE"))
        batch = batch_res.scalar_one_or_none()

        now = datetime.now(timezone.utc)
        group = TaskGroup(
            instruction_sheet_id=sheet_id, instruction_version_id=conf_ver_id,
            development_item_id=sheet.development_item_id, customer_id=sheet.customer_id,
            material_demand_batch_id=batch.id if batch else None,
            status=TaskGroupStatus.PLANNED.value,
            generated_by=actor_user_id, generated_at=now,
        )
        db.add(group)
        await db.flush()

        # Get dev item for display name
        from app.models.development_item import DevelopmentItem
        dev_res = await db.execute(select(DevelopmentItem).where(DevelopmentItem.id == sheet.development_item_id))
        dev = dev_res.scalar_one_or_none()
        style_no = dev.display_style_no if dev else version.internal_style_no_snapshot

        # Create three department tasks
        dept_order = [Department.CUTTING, Department.UPPER, Department.BOTTOM]
        dept_tasks = {}
        for i, dept in enumerate(dept_order):
            # Calculate initial material readiness
            readiness = await TaskService._calc_dept_readiness(db, conf_ver_id, dept)
            init_status = TaskStatus.WAITING_MATERIAL.value if readiness == MaterialReadiness.NOT_READY.value else TaskStatus.PLANNED.value
            if readiness == MaterialReadiness.READY.value:
                init_status = TaskStatus.READY.value

            dt = DepartmentTask(
                task_group_id=group.id, department=dept.value,
                task_name=f"{style_no} - {DEPARTMENT_LABELS[dept]}",
                sequence_no=i,
                status=init_status,
                planned_quantity=version.total_quantity,
                completed_quantity=0,
                material_readiness_status=readiness,
                material_readiness_checked_at=now,
                planned_start_at=None,
            )
            db.add(dt)
            dept_tasks[dept] = dt

        await db.flush()

        # Create default PROCESS dependencies: CUTTING -> UPPER
        if Department.CUTTING in dept_tasks and Department.UPPER in dept_tasks:
            dep = TaskDependency(
                predecessor_task_id=dept_tasks[Department.CUTTING].id,
                successor_task_id=dept_tasks[Department.UPPER].id,
                dependency_type="PROCESS",
                notes="裁断完成后面部才能开始",
            )
            db.add(dep)

        # Create progress events
        for dt in dept_tasks.values():
            event = TaskProgressEvent(
                department_task_id=dt.id, event_type="CREATED",
                from_status=None, to_status=dt.status,
                previous_completed_quantity=0, new_completed_quantity=0, quantity_delta=0,
                note=f"任务生成：{dt.task_name}", actor_user_id=actor_user_id,
            )
            db.add(event)

        await AuditService.log(db, action="TASKS_GENERATED", summary=f"生成部门任务组：指令单{sheet.instruction_no}", actor_user_id=actor_user_id, resource_type="task_group", resource_id=str(group.id), ip_address=ip_address, user_agent=user_agent)
        await db.flush()
        return group, list(dept_tasks.values())

    # ============ Readiness ============

    @staticmethod
    async def _calc_dept_readiness(db: AsyncSession, version_id: uuid.UUID, dept: Department) -> str:
        """Calculate material readiness for a department based on material demands."""
        # Get the demand batch for this version
        batch_res = await db.execute(select(MaterialDemandBatch).where(MaterialDemandBatch.instruction_version_id == version_id))
        batch = batch_res.scalar_one_or_none()
        if not batch:
            return MaterialReadiness.UNKNOWN.value

        demands = await db.execute(select(MaterialDemand).where(MaterialDemand.demand_batch_id == batch.id))
        demand_list = demands.scalars().all()

        relevant_categories = [cat for cat, depts in MATERIAL_DEPT_MAP.items() if dept.value in depts]
        if not relevant_categories:
            return MaterialReadiness.UNKNOWN.value

        relevant_demands = [d for d in demand_list if d.material_category.value in relevant_categories]
        if not relevant_demands:
            return MaterialReadiness.UNKNOWN.value

        # Also check outsole for BOTTOM
        has_partial = False
        all_ready = True
        for d in relevant_demands:
            if d.required_quantity <= 0:
                continue
            # Sum effective arrivals
            q = select(func.coalesce(func.sum(MaterialArrivalBatch.quantity), 0)).where(
                MaterialArrivalBatch.material_demand_id == d.id
            )
            voided_sub = select(MaterialArrival.id).where(MaterialArrival.voided_at.isnot(None)).subquery()
            q = q.where(MaterialArrivalBatch.material_arrival_id.not_in(select(voided_sub.c.id)))
            total = (await db.execute(q)).scalar() or Decimal("0")
            received = Decimal(str(total))

            if received >= d.required_quantity:
                continue
            elif received > 0:
                has_partial = True
                all_ready = False
            else:
                all_ready = False

        # For BOTTOM, also check outsole
        if dept == Department.BOTTOM:
            oc_res = await db.execute(select(OutsoleCase).where(OutsoleCase.instruction_version_id == version_id))
            oc = oc_res.scalar_one_or_none()
            if oc:
                total_outsole = (await db.execute(
                    select(func.coalesce(func.sum(OutsoleArrival.quantity), 0)).where(
                        OutsoleArrival.outsole_case_id == oc.id, OutsoleArrival.voided_at.is_(None)
                    )
                )).scalar() or Decimal("0")
                if Decimal(str(total_outsole)) < Decimal(str(oc.required_quantity)):
                    all_ready = False

        if all_ready:
            return MaterialReadiness.READY.value
        elif has_partial:
            return MaterialReadiness.PARTIAL.value
        return MaterialReadiness.NOT_READY.value

    @staticmethod
    async def refresh_task_readiness(db: AsyncSession, task_id: uuid.UUID, *, actor_user_id=None):
        task_res = await db.execute(select(DepartmentTask).where(DepartmentTask.id == task_id))
        task = task_res.scalar_one_or_none()
        if not task:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "DEPARTMENT_TASK_NOT_FOUND", "message": "部门任务不存在", "details": None})

        group_res = await db.execute(select(TaskGroup).where(TaskGroup.id == task.task_group_id))
        group = group_res.scalar_one()

        new_readiness = await TaskService._calc_dept_readiness(db, group.instruction_version_id, Department(task.department))
        old_readiness = task.material_readiness_status

        if new_readiness != old_readiness:
            task.material_readiness_status = new_readiness
            task.material_readiness_checked_at = datetime.now(timezone.utc)

            # Auto-transition to READY if materials are ready
            if new_readiness == MaterialReadiness.READY.value and task.status in (TaskStatus.PLANNED.value, TaskStatus.WAITING_MATERIAL.value):
                old_status = task.status
                task.status = TaskStatus.READY.value
                event = TaskProgressEvent(department_task_id=task.id, event_type="READINESS_REFRESHED", from_status=old_status, to_status=TaskStatus.READY.value, previous_completed_quantity=task.completed_quantity, new_completed_quantity=task.completed_quantity, quantity_delta=0, note="材料已齐套，自动标记为可开始", actor_user_id=actor_user_id)
                db.add(event)
            elif new_readiness == MaterialReadiness.NOT_READY.value and task.status == TaskStatus.READY.value:
                old_status = task.status
                task.status = TaskStatus.WAITING_MATERIAL.value
                event = TaskProgressEvent(department_task_id=task.id, event_type="READINESS_REFRESHED", from_status=old_status, to_status=TaskStatus.WAITING_MATERIAL.value, previous_completed_quantity=task.completed_quantity, new_completed_quantity=task.completed_quantity, quantity_delta=0, note="材料不足，退回等待材料状态", actor_user_id=actor_user_id)
                db.add(event)
            elif new_readiness != old_readiness:
                event = TaskProgressEvent(department_task_id=task.id, event_type="READINESS_REFRESHED", from_status=None, to_status=None, previous_completed_quantity=task.completed_quantity, new_completed_quantity=task.completed_quantity, quantity_delta=0, note=f"材料状态刷新：{old_readiness} -> {new_readiness}", actor_user_id=actor_user_id)
                db.add(event)

        await db.flush()
        return task

    # ============ Status Transitions ============

    ALLOWED_TRANSITIONS = {
        TaskStatus.PLANNED.value: {TaskStatus.WAITING_MATERIAL.value, TaskStatus.READY.value, TaskStatus.CANCELLED.value},
        TaskStatus.WAITING_MATERIAL.value: {TaskStatus.READY.value, TaskStatus.CANCELLED.value},
        TaskStatus.READY.value: {TaskStatus.WAITING_MATERIAL.value, TaskStatus.IN_PROGRESS.value},
        TaskStatus.IN_PROGRESS.value: {TaskStatus.PAUSED.value, TaskStatus.COMPLETED.value},
        TaskStatus.PAUSED.value: {TaskStatus.IN_PROGRESS.value, TaskStatus.CANCELLED.value},
        TaskStatus.COMPLETED.value: {TaskStatus.PLANNED.value},  # REOPEN only
        TaskStatus.CANCELLED.value: set(),
    }

    @staticmethod
    async def change_status(db, task: DepartmentTask, new_status: str, *, pause_reason=None, note=None, actor_user_id=None):
        from app.services.audit import AuditService

        allowed = TaskService.ALLOWED_TRANSITIONS.get(task.status, set())
        if new_status not in allowed:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "INVALID_TASK_TRANSITION", "message": f"不允许从「{TASK_STATUS_LABELS.get(TaskStatus(task.status), task.status)}」转为「{TASK_STATUS_LABELS.get(TaskStatus(new_status), new_status)}」", "details": None})

        if new_status == TaskStatus.PAUSED.value and (not pause_reason or not pause_reason.strip()):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "PAUSE_REASON_REQUIRED", "message": "暂停必须填写原因", "details": None})

        if new_status == TaskStatus.IN_PROGRESS.value and task.status not in (TaskStatus.PAUSED.value, TaskStatus.READY.value):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "TASK_NOT_READY", "message": "任务不满足开始条件", "details": None})

        if new_status == TaskStatus.IN_PROGRESS.value and task.status == TaskStatus.READY.value:
            # Check process dependency for UPPER
            if task.department == Department.UPPER.value:
                predecessors = await db.execute(select(TaskDependency).where(TaskDependency.successor_task_id == task.id, TaskDependency.dependency_type == "PROCESS"))
                for dep in predecessors.scalars().all():
                    pred_task = await db.execute(select(DepartmentTask).where(DepartmentTask.id == dep.predecessor_task_id))
                    pt = pred_task.scalar_one_or_none()
                    if pt and pt.status != TaskStatus.COMPLETED.value:
                        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "TASK_DEPENDENCY_NOT_COMPLETED", "message": "前置裁断任务未完成", "details": None})

        if new_status == TaskStatus.COMPLETED.value and task.status != TaskStatus.PAUSED.value:
            if task.completed_quantity != task.planned_quantity:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "COMPLETED_QUANTITY_MISMATCH", "message": f"完成数量({task.completed_quantity})不等于计划数量({task.planned_quantity})", "details": None})

        if new_status == TaskStatus.COMPLETED.value and task.completed_quantity == 0:
            task.completed_quantity = task.planned_quantity

        if new_status == TaskStatus.PLANNED.value and task.status == TaskStatus.COMPLETED.value:
            # REOPEN - admin only check at API layer
            pass

        old_status = task.status
        task.status = new_status
        now = datetime.now(timezone.utc)

        if new_status == TaskStatus.IN_PROGRESS.value and not task.actual_start_at:
            task.actual_start_at = now
        if new_status == TaskStatus.COMPLETED.value:
            task.actual_finish_at = now
            task.completed_quantity = task.planned_quantity
        if new_status == TaskStatus.PAUSED.value:
            task.pause_reason = pause_reason.strip() if pause_reason else None
        if new_status == TaskStatus.IN_PROGRESS.value and task.status == TaskStatus.PAUSED.value:
            task.pause_reason = None  # Clear on resume

        task.updated_by = actor_user_id

        # Progress event
        event_type_map = {
            TaskStatus.IN_PROGRESS.value: "STARTED" if old_status != TaskStatus.PAUSED.value else "RESUMED",
            TaskStatus.PAUSED.value: "PAUSED",
            TaskStatus.COMPLETED.value: "COMPLETED",
            TaskStatus.CANCELLED.value: "CANCELLED",
            TaskStatus.PLANNED.value: "REOPENED",
        }
        event_type = event_type_map.get(new_status, "PROGRESS_UPDATED")

        event = TaskProgressEvent(
            department_task_id=task.id, event_type=event_type,
            from_status=old_status, to_status=new_status,
            previous_completed_quantity=task.completed_quantity, new_completed_quantity=task.completed_quantity, quantity_delta=0,
            note=note or pause_reason, actor_user_id=actor_user_id,
        )
        db.add(event)

        # Update group status
        group = await db.execute(select(TaskGroup).where(TaskGroup.id == task.task_group_id))
        g = group.scalar_one()
        if g.status == TaskGroupStatus.PLANNED.value and new_status in (TaskStatus.IN_PROGRESS.value, TaskStatus.READY.value):
            g.status = TaskGroupStatus.ACTIVE.value
            g.activated_at = now
            g.activated_by = actor_user_id

        # Check if all three tasks are COMPLETED
        all_tasks = await db.execute(select(DepartmentTask).where(DepartmentTask.task_group_id == g.id))
        all_done = all(t.status == TaskStatus.COMPLETED.value for t in all_tasks.scalars().all())
        if all_done:
            g.status = TaskGroupStatus.COMPLETED.value
            g.completed_at = now

        await AuditService.log(db, action=f"TASK_{event_type}", summary=f"部门任务状态变更：{task.task_name}，{TASK_STATUS_LABELS.get(TaskStatus(old_status), old_status)} -> {TASK_STATUS_LABELS.get(TaskStatus(new_status), new_status)}", actor_user_id=actor_user_id, resource_type="department_task", resource_id=str(task.id))

        await db.flush()
        return task

    @staticmethod
    async def update_progress(db, task: DepartmentTask, completed_quantity: int, *, note=None, actor_user_id=None):
        if completed_quantity < 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "VALIDATION_ERROR", "message": "完成数量不能为负数", "details": None})
        if completed_quantity > task.planned_quantity:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "COMPLETED_QUANTITY_EXCEEDED", "message": "完成数量不能超过计划数量", "details": None})

        prev = task.completed_quantity
        delta = completed_quantity - prev
        task.completed_quantity = completed_quantity
        task.updated_by = actor_user_id

        event = TaskProgressEvent(
            department_task_id=task.id, event_type="PROGRESS_UPDATED",
            from_status=task.status, to_status=task.status,
            previous_completed_quantity=prev, new_completed_quantity=completed_quantity, quantity_delta=delta,
            note=note, actor_user_id=actor_user_id,
        )
        db.add(event)
        await db.flush()
        return task

    @staticmethod
    async def get_task_group(db, sheet_id: uuid.UUID):
        r = await db.execute(select(TaskGroup).where(TaskGroup.instruction_sheet_id == sheet_id).order_by(TaskGroup.generated_at.desc()).limit(1))
        return r.scalar_one_or_none()

    @staticmethod
    async def get_tasks(db, group_id: uuid.UUID):
        r = await db.execute(select(DepartmentTask).where(DepartmentTask.task_group_id == group_id).order_by(DepartmentTask.sequence_no))
        return r.scalars().all()

    @staticmethod
    async def get_events(db, task_id: uuid.UUID):
        r = await db.execute(select(TaskProgressEvent).where(TaskProgressEvent.department_task_id == task_id).order_by(TaskProgressEvent.created_at.desc()))
        return r.scalars().all()

    @staticmethod
    def task_to_dict(task: DepartmentTask) -> dict:
        return {
            "id": str(task.id), "task_group_id": str(task.task_group_id),
            "department": task.department, "department_label": DEPARTMENT_LABELS.get(Department(task.department), task.department),
            "task_name": task.task_name, "sequence_no": task.sequence_no,
            "status": task.status, "status_label": TASK_STATUS_LABELS.get(TaskStatus(task.status), task.status),
            "assigned_user_id": str(task.assigned_user_id) if task.assigned_user_id else None,
            "planned_quantity": task.planned_quantity, "completed_quantity": task.completed_quantity,
            "material_readiness_status": task.material_readiness_status,
            "planned_start_at": task.planned_start_at.isoformat() if task.planned_start_at else None,
            "planned_finish_at": task.planned_finish_at.isoformat() if task.planned_finish_at else None,
            "actual_start_at": task.actual_start_at.isoformat() if task.actual_start_at else None,
            "actual_finish_at": task.actual_finish_at.isoformat() if task.actual_finish_at else None,
            "pause_reason": task.pause_reason, "notes": task.notes,
        }

    # ============ Development Progress ============

    @staticmethod
    async def get_development_progress(db, dev_item_id: uuid.UUID) -> dict:
        """Calculate overall development progress for a dev item."""
        from app.models.development_item import DevelopmentItem
        dev_res = await db.execute(select(DevelopmentItem).options(selectinload(DevelopmentItem.customer)).where(DevelopmentItem.id == dev_item_id, DevelopmentItem.deleted_at.is_(None)))
        from sqlalchemy.orm import selectinload
        dev = dev_res.scalar_one_or_none()
        if not dev:
            return {}

        # Find latest instruction sheet
        sheet_res = await db.execute(select(InstructionSheet).where(InstructionSheet.development_item_id == dev_item_id, InstructionSheet.deleted_at.is_(None)).order_by(InstructionSheet.created_at.desc()).limit(1))
        sheet = sheet_res.scalar_one_or_none()

        if not sheet:
            return {"development_item_id": str(dev_item_id), "display_style_no": dev.display_style_no, "customer_name": dev.customer.name if dev.customer else None, "overall_stage": "等待指令单", "overall_status": "NO_INSTRUCTION", "progress_percent": 0}

        if sheet.status != InstructionStatus.CONFIRMED.value:
            return {"development_item_id": str(dev_item_id), "instruction_sheet_id": str(sheet.id), "display_style_no": dev.display_style_no, "customer_name": dev.customer.name if dev.customer else None, "overall_stage": "等待指令单确认", "overall_status": "INSTRUCTION_NOT_CONFIRMED", "progress_percent": 5}

        group = await TaskService.get_task_group(db, sheet.id)
        if not group:
            return {"development_item_id": str(dev_item_id), "instruction_sheet_id": str(sheet.id), "display_style_no": dev.display_style_no, "customer_name": dev.customer.name if dev.customer else None, "overall_stage": "等待生成任务", "overall_status": "NO_TASK_GROUP", "progress_percent": 10}

        tasks = await TaskService.get_tasks(db, group.id)
        task_dicts = [TaskService.task_to_dict(t) for t in tasks]
        dept_statuses = {t.department: t.status for t in tasks}

        # Determine overall stage
        overall = "进行中"
        overall_status = "IN_PROGRESS"
        progress = 30

        if any(t.status == TaskStatus.IN_PROGRESS.value for t in tasks):
            if dept_statuses.get(Department.CUTTING.value) == TaskStatus.IN_PROGRESS.value:
                overall = "裁断"
                progress = 35
            elif dept_statuses.get(Department.UPPER.value) == TaskStatus.IN_PROGRESS.value:
                overall = "面部"
                progress = 55
            elif dept_statuses.get(Department.BOTTOM.value) == TaskStatus.IN_PROGRESS.value:
                overall = "底部"
                progress = 75
        elif any(t.status == TaskStatus.PAUSED.value for t in tasks):
            overall = "已暂停"
            overall_status = "PAUSED"
            progress = 30
        elif any(t.status == TaskStatus.WAITING_MATERIAL.value for t in tasks) and all(t.material_readiness_status in (MaterialReadiness.NOT_READY.value, MaterialReadiness.PARTIAL.value) for t in tasks):
            overall = "等待材料"
            overall_status = "WAITING_MATERIAL"
            progress = 20
        elif all(t.status == TaskStatus.COMPLETED.value for t in tasks):
            overall = "开发完成"
            overall_status = "COMPLETED"
            progress = 100

        paused_depts = [DEPARTMENT_LABELS.get(Department(t.department), t.department) for t in tasks if t.status == TaskStatus.PAUSED.value]
        current_dept = next((DEPARTMENT_LABELS.get(Department(t.department), t.department) for t in tasks if t.status == TaskStatus.IN_PROGRESS.value), None)

        return {
            "development_item_id": str(dev_item_id),
            "instruction_sheet_id": str(sheet.id),
            "task_group_id": str(group.id),
            "display_style_no": dev.display_style_no,
            "customer_name": dev.customer.name if dev.customer else None,
            "overall_stage": overall,
            "overall_status": overall_status,
            "progress_percent": progress,
            "cutting_status": dept_statuses.get(Department.CUTTING.value),
            "upper_status": dept_statuses.get(Department.UPPER.value),
            "bottom_status": dept_statuses.get(Department.BOTTOM.value),
            "material_readiness": {t.department: t.material_readiness_status for t in tasks},
            "current_department": current_dept,
            "paused_departments": paused_depts,
            "target_date": dev.target_date.isoformat() if dev.target_date else None,
            "updated_at": group.updated_at.isoformat() if group.updated_at else None,
            "tasks": task_dicts,
        }
