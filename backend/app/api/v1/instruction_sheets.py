"""Instruction sheet API endpoints."""

import math
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import get_current_active_user, require_roles
from app.db.session import get_db
from app.models.instruction_sheet import InstructionSheet, InstructionStatus
from app.models.user import User, UserRole
from app.schemas.instruction import (
    CompareResult,
    InstructionSheetBrief,
    InstructionSheetListResponse,
    MaterialRequirementInput,
    RejectRequest,
    ReviewRecordListResponse,
    ReviewRecordResponse,
    SizeAllocationInput,
    VersionCreateRequest,
    VersionListResponse,
    VersionResponse,
)
from app.services.instruction import InstructionService

router = APIRouter(tags=["instruction_sheets"])

# Permissions: who can create/edit
CAN_CREATE_ROLES = {UserRole.ADMIN, UserRole.BUSINESS}
CAN_CONFIRM_ROLES = {UserRole.ADMIN, UserRole.MANAGEMENT}


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("User-Agent")


def _can_modify_workflow(user: User, sheet: InstructionSheet) -> bool:
    """Check if user can modify an instruction sheet."""
    if user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.BUSINESS:
        return sheet.owner_user_id == user.id
    return False


# ============ Create & List ============


@router.post("/development-items/{development_item_id}/instruction-sheet", status_code=201)
async def create_instruction_sheet(
    development_item_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Create an instruction sheet from a development item (ADMIN, BUSINESS)."""
    if current_user.role not in CAN_CREATE_ROLES:
        from fastapi import HTTPException, status as http_status
        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail={
                "code": "AUTH_PERMISSION_DENIED",
                "message": "您没有创建指令单的权限",
                "details": None,
            },
        )

    sheet = await InstructionService.create_from_development(
        db,
        development_item_id=development_item_id,
        created_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    return await InstructionService.sheet_to_brief(db, sheet)


@router.get("/instruction-sheets")
async def list_instruction_sheets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str | None = Query(None),
    customer_id: str | None = Query(None),
    development_item_id: str | None = Query(None),
    owner_user_id: str | None = Query(None),
    status: InstructionStatus | None = Query(None),
    created_from: str | None = Query(None),
    created_to: str | None = Query(None),
    confirmed_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List instruction sheets with pagination and filtering.

    - ADMIN, MANAGEMENT: see all
    - BUSINESS: see confirmed + own drafts/in_review/rejected
    - Production roles: only confirmed
    """
    sheets, total = await InstructionService.list_sheets(
        db,
        page=page,
        page_size=page_size,
        keyword=keyword,
        customer_id=customer_id,
        development_item_id=development_item_id,
        owner_user_id=owner_user_id,
        status=status,
        created_from=created_from,
        created_to=created_to,
        confirmed_only=confirmed_only,
    )

    items = []
    for s in sheets:
        # Permission filter
        if current_user.role not in {UserRole.ADMIN, UserRole.MANAGEMENT}:
            if current_user.role == UserRole.BUSINESS:
                # BUSINESS: see confirmed + own
                if s.status != InstructionStatus.CONFIRMED and s.owner_user_id != current_user.id:
                    continue
            else:
                # Production: only confirmed
                if s.status != InstructionStatus.CONFIRMED:
                    continue

        items.append(InstructionSheetBrief(**await InstructionService.sheet_to_brief(db, s)))

    # Recalculate total (since we filtered)
    actual_total = len(items)
    # Apply pagination on filtered results
    start = (page - 1) * page_size
    end = start + page_size
    paginated = items[start:end]

    return InstructionSheetListResponse(
        items=paginated,
        total=actual_total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(actual_total / page_size)),
    )


@router.get("/instruction-sheets/{instruction_id}")
async def get_instruction_sheet(
    instruction_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get an instruction sheet detail."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    # Permission check for non-ADMIN/MANAGEMENT
    if current_user.role not in {UserRole.ADMIN, UserRole.MANAGEMENT}:
        if current_user.role == UserRole.BUSINESS:
            if sheet.status != InstructionStatus.CONFIRMED and sheet.owner_user_id != current_user.id:
                from fastapi import HTTPException, status as http_status
                raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限查看", "details": None})
        else:
            if sheet.status != InstructionStatus.CONFIRMED:
                from fastapi import HTTPException, status as http_status
                raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限查看", "details": None})

    return await InstructionService.sheet_to_brief(db, sheet)


# ============ Versions ============


@router.get("/instruction-sheets/{instruction_id}/versions")
async def list_versions(
    instruction_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List all versions of an instruction sheet."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    # Permission: all authenticated can view confirmed versions
    if current_user.role not in {UserRole.ADMIN, UserRole.MANAGEMENT, UserRole.BUSINESS}:
        if sheet.status != InstructionStatus.CONFIRMED:
            from fastapi import HTTPException, status as http_status
            raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限查看", "details": None})

    versions = await InstructionService.list_versions(db, instruction_id)
    items = []
    for v in versions:
        items.append(VersionResponse(**await InstructionService.version_to_response(db, v)))

    return VersionListResponse(items=items, total=len(items))


@router.get("/instruction-sheets/{instruction_id}/versions/{version_id}")
async def get_version(
    instruction_id: uuid.UUID,
    version_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Get a specific version of an instruction sheet."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    if current_user.role not in {UserRole.ADMIN, UserRole.MANAGEMENT, UserRole.BUSINESS}:
        if sheet.status != InstructionStatus.CONFIRMED:
            from fastapi import HTTPException, status as http_status
            raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限查看", "details": None})

    version = await InstructionService.get_version(db, instruction_id, version_id)
    return VersionResponse(**await InstructionService.version_to_response(db, version))


@router.post("/instruction-sheets/{instruction_id}/versions", status_code=201)
async def create_new_version(
    instruction_id: uuid.UUID,
    body: VersionCreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Create a new version of an instruction sheet (ADMIN, BUSINESS owner)."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    if not _can_modify_workflow(current_user, sheet):
        from fastapi import HTTPException, status as http_status
        raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限修改", "details": None})

    # Build version data
    version_data = body.model_dump(exclude={"sizes", "materials"})
    version = await InstructionService.create_new_version(
        db,
        sheet=sheet,
        version_data=version_data,
        sizes=body.sizes,
        materials=body.materials,
        created_by=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()

    return VersionResponse(**await InstructionService.version_to_response(db, version))


# ============ Workflow ============


@router.post("/instruction-sheets/{instruction_id}/submit")
async def submit(
    instruction_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Submit instruction sheet for review (ADMIN, BUSINESS owner)."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    if not _can_modify_workflow(current_user, sheet):
        from fastapi import HTTPException, status as http_status
        raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})

    await InstructionService.submit(
        db, sheet,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "指令单已提交审核"}


@router.post("/instruction-sheets/{instruction_id}/confirm")
async def confirm(
    instruction_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Confirm an instruction sheet (ADMIN, MANAGEMENT only)."""
    if current_user.role not in CAN_CONFIRM_ROLES:
        from fastapi import HTTPException, status as http_status
        raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "只有管理或系统管理员可以确认指令单", "details": None})

    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    await InstructionService.confirm(
        db, sheet,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "指令单已确认"}


@router.post("/instruction-sheets/{instruction_id}/reject")
async def reject(
    instruction_id: uuid.UUID,
    body: RejectRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Reject an instruction sheet (ADMIN, MANAGEMENT only). Must provide comment."""
    if current_user.role not in CAN_CONFIRM_ROLES:
        from fastapi import HTTPException, status as http_status
        raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "只有管理或系统管理员可以驳回指令单", "details": None})

    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    await InstructionService.reject(
        db, sheet, comment=body.comment,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "指令单已驳回"}


@router.post("/instruction-sheets/{instruction_id}/start-revision")
async def start_revision(
    instruction_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Start a revision from the confirmed version (ADMIN, BUSINESS owner)."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    if not _can_modify_workflow(current_user, sheet):
        from fastapi import HTTPException, status as http_status
        raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限", "details": None})

    version = await InstructionService.start_revision(
        db, sheet,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return VersionResponse(**await InstructionService.version_to_response(db, version))


@router.post("/instruction-sheets/{instruction_id}/cancel")
async def cancel(
    instruction_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Cancel an instruction sheet (ADMIN, BUSINESS owner)."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)

    # Only ADMIN or the BUSINESS owner can cancel
    if current_user.role != UserRole.ADMIN and not (
        current_user.role == UserRole.BUSINESS and sheet.owner_user_id == current_user.id
    ):
        from fastapi import HTTPException, status as http_status
        raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail={"code": "AUTH_PERMISSION_DENIED", "message": "没有权限取消", "details": None})

    await InstructionService.cancel(
        db, sheet,
        actor_user_id=current_user.id,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    await db.commit()
    return {"code": 200, "message": "指令单已取消"}


# ============ Reviews ============


@router.get("/instruction-sheets/{instruction_id}/reviews")
async def list_reviews(
    instruction_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List review records for an instruction sheet."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)
    records = await InstructionService.list_reviews(db, instruction_id)
    items = []
    for r in records:
        items.append(ReviewRecordResponse(**await InstructionService.review_to_response(db, r)))
    return ReviewRecordListResponse(items=items, total=len(items))


# ============ Version Comparison ============


@router.get("/instruction-sheets/{instruction_id}/compare")
async def compare_versions(
    instruction_id: uuid.UUID,
    from_version_id: uuid.UUID = Query(...),
    to_version_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Compare two versions of an instruction sheet."""
    sheet = await InstructionService.get_sheet_by_id(db, instruction_id)
    result = await InstructionService.compare_versions(
        db, instruction_id, from_version_id, to_version_id
    )
    return CompareResult(**result)
