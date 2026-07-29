"""Instruction sheet service: creation, versioning, workflow, comparison."""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional, Sequence, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.customer import Customer
from app.models.development_item import DevelopmentItem
from app.models.instruction_material_requirement import (
    CATEGORY_LABELS,
    SUPPLIER_SOURCE_LABELS,
    InstructionMaterialRequirement,
    MaterialCategory,
    SupplierSource,
)
from app.models.instruction_review_record import (
    ACTION_LABELS,
    InstructionReviewRecord,
    ReviewAction,
)
from app.models.instruction_sheet import (
    STATUS_LABELS_IS,
    InstructionSheet,
    InstructionStatus,
)
from app.models.instruction_size_allocation import InstructionSizeAllocation
from app.models.instruction_version import (
    OUTSOLE_LABELS,
    InstructionVersion,
    OutsoleSourceType,
    VersionOrigin,
)
from app.models.user import User, UserRole
from app.schemas.instruction import (
    MaterialRequirementInput,
    SizeAllocationInput,
)

# Valid status transitions
ALLOWED_TRANSITIONS_IS: dict[InstructionStatus, set[InstructionStatus]] = {
    InstructionStatus.DRAFT: {InstructionStatus.IN_REVIEW, InstructionStatus.CANCELLED},
    InstructionStatus.REJECTED: {InstructionStatus.IN_REVIEW, InstructionStatus.CANCELLED},
    InstructionStatus.IN_REVIEW: {InstructionStatus.CONFIRMED, InstructionStatus.REJECTED},
    InstructionStatus.CONFIRMED: {InstructionStatus.REVISING},
    InstructionStatus.REVISING: {InstructionStatus.IN_REVIEW, InstructionStatus.CANCELLED},
    InstructionStatus.CANCELLED: set(),
}


def _generate_instruction_no() -> str:
    """Generate a unique instruction number: IS-YYYYMMDD-XXXX (UUID shortcode)."""
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    short = uuid.uuid4().hex[:6].upper()
    return f"IS-{today}-{short}"


SENSITIVE_FIELD_SKIP = {
    "password", "password_hash", "access_token", "refresh_token",
    "token", "secret_key", "app_secret",
}


class InstructionService:
    """Handles instruction sheet lifecycle, versioning, and workflow."""

    # ============ Sheet CRUD ============

    @staticmethod
    async def list_sheets(
        db: AsyncSession,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: Optional[str] = None,
        customer_id: Optional[str] = None,
        development_item_id: Optional[str] = None,
        owner_user_id: Optional[str] = None,
        status: Optional[InstructionStatus] = None,
        created_from: Optional[str] = None,
        created_to: Optional[str] = None,
        confirmed_only: bool = False,
    ) -> tuple[Sequence[InstructionSheet], int]:
        """List instruction sheets with pagination and filtering."""
        filters = [InstructionSheet.deleted_at.is_(None)]

        if keyword:
            like = f"%{keyword}%"
            filters.append(InstructionSheet.instruction_no.ilike(like))

        if customer_id:
            try:
                cid = uuid.UUID(customer_id)
                filters.append(InstructionSheet.customer_id == cid)
            except ValueError:
                pass

        if development_item_id:
            try:
                did = uuid.UUID(development_item_id)
                filters.append(InstructionSheet.development_item_id == did)
            except ValueError:
                pass

        if owner_user_id:
            try:
                oid = uuid.UUID(owner_user_id)
                filters.append(InstructionSheet.owner_user_id == oid)
            except ValueError:
                pass

        if status:
            filters.append(InstructionSheet.status == status)

        if created_from:
            try:
                cf = datetime.fromisoformat(created_from)
                filters.append(InstructionSheet.created_at >= cf)
            except ValueError:
                pass

        if created_to:
            try:
                ct = datetime.fromisoformat(created_to)
                filters.append(InstructionSheet.created_at <= ct)
            except ValueError:
                pass

        if confirmed_only:
            filters.append(InstructionSheet.status == InstructionStatus.CONFIRMED)

        count_query = select(func.count()).select_from(InstructionSheet).where(*filters)
        total_result = await db.execute(count_query)
        total = total_result.scalar() or 0

        query = (
            select(InstructionSheet)
            .options(
                selectinload(InstructionSheet.development_item),
                selectinload(InstructionSheet.customer),
            )
            .where(*filters)
            .order_by(InstructionSheet.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        result = await db.execute(query)
        sheets = result.scalars().all()

        return sheets, total

    @staticmethod
    async def get_sheet_by_id(db: AsyncSession, sheet_id: uuid.UUID) -> InstructionSheet:
        """Get a non-deleted instruction sheet by ID."""
        result = await db.execute(
            select(InstructionSheet)
            .options(
                selectinload(InstructionSheet.development_item),
                selectinload(InstructionSheet.customer),
            )
            .where(InstructionSheet.id == sheet_id)
            .where(InstructionSheet.deleted_at.is_(None))
        )
        sheet = result.scalar_one_or_none()
        if sheet is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "INSTRUCTION_NOT_FOUND",
                    "message": "指令单不存在",
                    "details": None,
                },
            )
        return sheet

    @staticmethod
    async def create_from_development(
        db: AsyncSession,
        development_item_id: uuid.UUID,
        *,
        created_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InstructionSheet:
        """Create an instruction sheet from a development item.

        Copies customer/style snapshots into version 1.
        """
        from app.services.audit import AuditService

        # Load development item with customer
        dev_result = await db.execute(
            select(DevelopmentItem)
            .options(selectinload(DevelopmentItem.customer))
            .where(DevelopmentItem.id == development_item_id)
            .where(DevelopmentItem.deleted_at.is_(None))
        )
        dev = dev_result.scalar_one_or_none()
        if dev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "DEVELOPMENT_NOT_FOUND",
                    "message": "开发款不存在",
                    "details": None,
                },
            )

        # Check status — must be at least PENDING_CONFIRMATION or READY
        if dev.status.value not in ("PENDING_CONFIRMATION", "READY_FOR_INSTRUCTION"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "DEVELOPMENT_NOT_READY",
                    "message": "开发款状态必须是「等待确认」或「可生成指令单」才能创建指令单",
                    "details": None,
                },
            )

        # Check no existing non-deleted instruction sheet for this dev item
        existing = await db.execute(
            select(InstructionSheet).where(
                InstructionSheet.development_item_id == development_item_id,
                InstructionSheet.deleted_at.is_(None),
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "INSTRUCTION_ALREADY_EXISTS",
                    "message": "该开发款已存在指令单",
                    "details": None,
                },
            )

        # Generate unique instruction_no
        for _ in range(5):
            instruction_no = _generate_instruction_no()
            dup = await db.execute(
                select(InstructionSheet).where(
                    InstructionSheet.instruction_no == instruction_no
                )
            )
            if dup.scalar_one_or_none() is None:
                break
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "code": "INTERNAL_ERROR",
                    "message": "无法生成唯一指令单编号",
                    "details": None,
                },
            )

        # Determine owner — use dev item owner or creator
        owner_id = dev.owner_user_id or created_by

        sheet = InstructionSheet(
            instruction_no=instruction_no,
            development_item_id=development_item_id,
            customer_id=dev.customer_id,
            owner_user_id=owner_id,
            status=InstructionStatus.DRAFT,
            created_by=created_by,
            updated_by=created_by,
        )
        db.add(sheet)
        await db.flush()

        # Create version 1 — snapshots from development item
        customer = dev.customer
        v1 = await InstructionService._create_version_internal(
            db,
            sheet=sheet,
            version_number=1,
            version_origin=VersionOrigin.DEVELOPMENT_COPY,
            based_on_version_id=None,
            snapshot_customer_code=customer.customer_code if customer else "",
            snapshot_customer_name=customer.name if customer else "",
            snapshot_customer_style_no=dev.customer_style_no,
            snapshot_internal_style_no=dev.internal_style_no,
            product_name=dev.product_name,
            product_category=dev.product_category,
            season=dev.season,
            color_description=dev.color_description,
            total_quantity=dev.sample_quantity,
            size_system=None,
            sample_purpose=None,
            requirements_summary=dev.requirements_summary,
            sizes=[],
            materials=[],
            created_by=created_by,
        )

        sheet.current_version_id = v1.id

        await AuditService.log(
            db,
            action="INSTRUCTION_CREATED",
            summary=f"创建指令单：{instruction_no}，从开发款：{dev.internal_style_no}",
            actor_user_id=created_by,
            resource_type="instruction_sheet",
            resource_id=str(sheet.id),
            after_data={
                "instruction_no": instruction_no,
                "development_item_id": str(development_item_id),
                "version_number": 1,
            },
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return sheet

    @staticmethod
    async def create_new_version(
        db: AsyncSession,
        sheet: InstructionSheet,
        *,
        version_data: dict,
        sizes: list[SizeAllocationInput],
        materials: list[MaterialRequirementInput],
        created_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InstructionVersion:
        """Create a new version by copying from the current version.

        Uses SELECT FOR UPDATE on the sheet to prevent concurrent version conflicts.
        """
        from app.services.audit import AuditService

        # Lock the sheet row
        lock_result = await db.execute(
            select(InstructionSheet)
            .with_for_update()
            .where(InstructionSheet.id == sheet.id)
        )
        sheet_locked = lock_result.scalar_one()

        # Status check
        if sheet_locked.status in (InstructionStatus.CONFIRMED, InstructionStatus.CANCELLED):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_INSTRUCTION_STATUS",
                    "message": (
                        f"当前状态「{STATUS_LABELS_IS[sheet_locked.status]}」"
                        "不允许直接创建新版本"
                    ),
                    "details": None,
                },
            )

        # Determine which version to base on
        base_version = None
        # Figure out next version number
        max_v_result = await db.execute(
            select(func.max(InstructionVersion.version_number)).where(
                InstructionVersion.instruction_sheet_id == sheet.id
            )
        )
        current_max = max_v_result.scalar() or 0
        version_number = current_max + 1

        # Load the current version for snapshot base
        if sheet.current_version_id:
            base_result = await db.execute(
                select(InstructionVersion).where(
                    InstructionVersion.id == sheet.current_version_id
                )
            )
            base_version = base_result.scalar_one_or_none()

        # Build snapshot data — use base version snapshots if not overridden
        snapshot_cc = (
            base_version.customer_code_snapshot if base_version else sheet.customer_id
        )
        snapshot_cn = (
            base_version.customer_name_snapshot if base_version else ""
        )
        snapshot_csn = (
            base_version.customer_style_no_snapshot if base_version else None
        )
        snapshot_isn = (
            base_version.internal_style_no_snapshot if base_version else ""
        )

        new_version = await InstructionService._create_version_internal(
            db,
            sheet=sheet_locked,
            version_number=version_number,
            version_origin=VersionOrigin.MANUAL,
            based_on_version_id=base_version.id if base_version else None,
            snapshot_customer_code=snapshot_cc,
            snapshot_customer_name=snapshot_cn,
            snapshot_customer_style_no=snapshot_csn,
            snapshot_internal_style_no=snapshot_isn,
            product_name=version_data.get("product_name", base_version.product_name if base_version else None),
            product_category=version_data.get("product_category", base_version.product_category if base_version else None),
            season=version_data.get("season", base_version.season if base_version else None),
            color_description=version_data.get("color_description", base_version.color_description if base_version else None),
            total_quantity=version_data.get("total_quantity", base_version.total_quantity if base_version else 1),
            size_system=version_data.get("size_system", base_version.size_system if base_version else None),
            sample_purpose=version_data.get("sample_purpose", base_version.sample_purpose if base_version else None),
            upper_requirements=version_data.get("upper_requirements", base_version.upper_requirements if base_version else None),
            lining_requirements=version_data.get("lining_requirements", base_version.lining_requirements if base_version else None),
            bottom_requirements=version_data.get("bottom_requirements", base_version.bottom_requirements if base_version else None),
            workmanship_requirements=version_data.get("workmanship_requirements", base_version.workmanship_requirements if base_version else None),
            packaging_requirements=version_data.get("packaging_requirements", base_version.packaging_requirements if base_version else None),
            other_requirements=version_data.get("other_requirements", base_version.other_requirements if base_version else None),
            outsole_source_type=version_data.get("outsole_source_type", base_version.outsole_source_type if base_version else None),
            outsole_supplier_name=version_data.get("outsole_supplier_name", base_version.outsole_supplier_name if base_version else None),
            outsole_mold_notes=version_data.get("outsole_mold_notes", base_version.outsole_mold_notes if base_version else None),
            customer_material_notes=version_data.get("customer_material_notes", base_version.customer_material_notes if base_version else None),
            sizes=sizes,
            materials=materials,
            created_by=created_by,
        )

        sheet_locked.current_version_id = new_version.id
        sheet_locked.updated_by = created_by

        await AuditService.log(
            db,
            action="INSTRUCTION_VERSION_CREATED",
            summary=f"创建指令单新版本：{sheet_locked.instruction_no}，v{version_number}",
            actor_user_id=created_by,
            resource_type="instruction_version",
            resource_id=str(new_version.id),
            after_data={"version_number": version_number, "total_quantity": new_version.total_quantity},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return new_version

    @staticmethod
    async def _create_version_internal(
        db: AsyncSession,
        sheet: InstructionSheet,
        version_number: int,
        version_origin: VersionOrigin,
        based_on_version_id: Optional[uuid.UUID],
        snapshot_customer_code: str,
        snapshot_customer_name: str,
        snapshot_customer_style_no: Optional[str],
        snapshot_internal_style_no: str,
        product_name: Optional[str],
        product_category: Optional[str],
        season: Optional[str],
        color_description: Optional[str],
        total_quantity: int,
        size_system: Optional[str],
        sample_purpose: Optional[str],
        requirements_summary: Optional[str] = None,
        upper_requirements: Optional[str] = None,
        lining_requirements: Optional[str] = None,
        bottom_requirements: Optional[str] = None,
        workmanship_requirements: Optional[str] = None,
        packaging_requirements: Optional[str] = None,
        other_requirements: Optional[str] = None,
        outsole_source_type: Optional[OutsoleSourceType] = None,
        outsole_supplier_name: Optional[str] = None,
        outsole_mold_notes: Optional[str] = None,
        customer_material_notes: Optional[str] = None,
        sizes: Sequence[SizeAllocationInput] = (),
        materials: Sequence[MaterialRequirementInput] = (),
        created_by: Optional[uuid.UUID] = None,
    ) -> InstructionVersion:
        """Internal: create a version with all its allocations and materials."""
        version = InstructionVersion(
            instruction_sheet_id=sheet.id,
            version_number=version_number,
            version_origin=version_origin,
            based_on_version_id=based_on_version_id,
            customer_code_snapshot=snapshot_customer_code.strip(),
            customer_name_snapshot=snapshot_customer_name.strip(),
            customer_style_no_snapshot=snapshot_customer_style_no.strip() if snapshot_customer_style_no else None,
            internal_style_no_snapshot=snapshot_internal_style_no.strip(),
            product_name=product_name.strip() if product_name else None,
            product_category=product_category.strip() if product_category else None,
            season=season.strip() if season else None,
            color_description=color_description.strip() if color_description else None,
            total_quantity=total_quantity,
            size_system=size_system,
            sample_purpose=sample_purpose,
            upper_requirements=upper_requirements,
            lining_requirements=lining_requirements,
            bottom_requirements=bottom_requirements,
            workmanship_requirements=workmanship_requirements,
            packaging_requirements=packaging_requirements,
            other_requirements=other_requirements,
            outsole_source_type=outsole_source_type,
            outsole_supplier_name=outsole_supplier_name,
            outsole_mold_notes=outsole_mold_notes,
            customer_material_notes=customer_material_notes,
            created_by=created_by,
        )
        db.add(version)
        await db.flush()

        # Size allocations
        for i, s in enumerate(sizes):
            alloc = InstructionSizeAllocation(
                instruction_version_id=version.id,
                size_label=s.size_label.strip(),
                quantity=s.quantity,
                sort_order=s.sort_order if s.sort_order else i,
            )
            db.add(alloc)

        # Material requirements
        for i, m in enumerate(materials):
            mat = InstructionMaterialRequirement(
                instruction_version_id=version.id,
                material_category=m.material_category,
                material_name=m.material_name.strip(),
                color=m.color.strip() if m.color else None,
                specification=m.specification.strip() if m.specification else None,
                supplier_source=m.supplier_source,
                supplier_name=m.supplier_name.strip() if m.supplier_name else None,
                unit=m.unit,
                estimated_usage=m.estimated_usage,
                required_quantity=m.required_quantity,
                customer_supplied=m.customer_supplied,
                notes=m.notes.strip() if m.notes else None,
                sort_order=m.sort_order if m.sort_order else i,
            )
            db.add(mat)

        await db.flush()
        return version

    # ============ Version Queries ============

    @staticmethod
    async def list_versions(
        db: AsyncSession,
        sheet_id: uuid.UUID,
    ) -> Sequence[InstructionVersion]:
        """List all versions for an instruction sheet."""
        result = await db.execute(
            select(InstructionVersion)
            .where(InstructionVersion.instruction_sheet_id == sheet_id)
            .order_by(InstructionVersion.version_number.desc())
        )
        return result.scalars().all()

    @staticmethod
    async def get_version(
        db: AsyncSession,
        sheet_id: uuid.UUID,
        version_id: uuid.UUID,
    ) -> InstructionVersion:
        """Get a specific version."""
        result = await db.execute(
            select(InstructionVersion).where(
                InstructionVersion.id == version_id,
                InstructionVersion.instruction_sheet_id == sheet_id,
            )
        )
        version = result.scalar_one_or_none()
        if version is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "INSTRUCTION_VERSION_NOT_FOUND",
                    "message": "指令单版本不存在",
                    "details": None,
                },
            )
        return version

    @staticmethod
    async def get_version_sizes(
        db: AsyncSession,
        version_id: uuid.UUID,
    ) -> Sequence[InstructionSizeAllocation]:
        """Get sizes for a version."""
        result = await db.execute(
            select(InstructionSizeAllocation)
            .where(InstructionSizeAllocation.instruction_version_id == version_id)
            .order_by(InstructionSizeAllocation.sort_order)
        )
        return result.scalars().all()

    @staticmethod
    async def get_version_materials(
        db: AsyncSession,
        version_id: uuid.UUID,
    ) -> Sequence[InstructionMaterialRequirement]:
        """Get materials for a version."""
        result = await db.execute(
            select(InstructionMaterialRequirement)
            .where(InstructionMaterialRequirement.instruction_version_id == version_id)
            .order_by(InstructionMaterialRequirement.sort_order)
        )
        return result.scalars().all()

    # ============ Review Records ============

    @staticmethod
    async def list_reviews(
        db: AsyncSession,
        sheet_id: uuid.UUID,
    ) -> Sequence[InstructionReviewRecord]:
        """List review records for an instruction sheet."""
        result = await db.execute(
            select(InstructionReviewRecord)
            .where(InstructionReviewRecord.instruction_sheet_id == sheet_id)
            .order_by(InstructionReviewRecord.created_at.desc())
        )
        return result.scalars().all()

    # ============ Workflow ============

    @staticmethod
    async def submit(
        db: AsyncSession,
        sheet: InstructionSheet,
        *,
        actor_user_id: uuid.UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InstructionSheet:
        """Submit an instruction sheet for review."""
        from app.services.audit import AuditService

        if sheet.status not in (InstructionStatus.DRAFT, InstructionStatus.REJECTED, InstructionStatus.REVISING):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_INSTRUCTION_STATUS",
                    "message": f"当前状态「{STATUS_LABELS_IS[sheet.status]}」不允许提交",
                    "details": None,
                },
            )

        # Validate current version
        if not sheet.current_version_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INSTRUCTION_NOT_READY",
                    "message": "指令单没有当前版本",
                    "details": None,
                },
            )

        cur_ver = await db.execute(
            select(InstructionVersion).where(
                InstructionVersion.id == sheet.current_version_id
            )
        )
        version = cur_ver.scalar_one()

        # Validate
        if version.total_quantity <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INSTRUCTION_NOT_READY",
                    "message": "总数量必须大于0",
                    "details": None,
                },
            )

        if not version.internal_style_no_snapshot:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INSTRUCTION_NOT_READY",
                    "message": "内部款号不能为空",
                    "details": None,
                },
            )

        if not version.customer_code_snapshot:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INSTRUCTION_NOT_READY",
                    "message": "客户代码不能为空",
                    "details": None,
                },
            )

        # Validate sizes
        sizes = await InstructionService.get_version_sizes(db, version.id)
        if not sizes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SIZE_ALLOCATION_REQUIRED",
                    "message": "必须至少有一条尺码分配",
                    "details": None,
                },
            )

        # Check for duplicate size labels
        seen_labels = set()
        for s in sizes:
            if s.size_label in seen_labels:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "DUPLICATE_SIZE",
                        "message": f"重复的尺码标签：{s.size_label}",
                        "details": None,
                    },
                )
            seen_labels.add(s.size_label)
            if s.quantity <= 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "VALIDATION_ERROR",
                        "message": f"尺码 {s.size_label} 的数量必须大于0",
                        "details": None,
                    },
                )

        total_size_qty = sum(s.quantity for s in sizes)
        if total_size_qty != version.total_quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SIZE_QUANTITY_MISMATCH",
                    "message": (
                        f"尺码数量合计（{total_size_qty}）"
                        f"与指令单总数量（{version.total_quantity}）不一致"
                    ),
                    "details": None,
                },
            )

        old_status = sheet.status
        sheet.status = InstructionStatus.IN_REVIEW
        sheet.updated_by = actor_user_id

        # Write review record
        record = InstructionReviewRecord(
            instruction_sheet_id=sheet.id,
            instruction_version_id=version.id,
            action=ReviewAction.SUBMITTED,
            from_status=old_status.value,
            to_status=InstructionStatus.IN_REVIEW.value,
            actor_user_id=actor_user_id,
        )
        db.add(record)

        await AuditService.log(
            db,
            action="INSTRUCTION_SUBMITTED",
            summary=f"提交指令单审核：{sheet.instruction_no}，v{version.version_number}",
            actor_user_id=actor_user_id,
            resource_type="instruction_sheet",
            resource_id=str(sheet.id),
            before_data={"status": old_status.value},
            after_data={"status": InstructionStatus.IN_REVIEW.value, "version_number": version.version_number},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return sheet

    @staticmethod
    async def confirm(
        db: AsyncSession,
        sheet: InstructionSheet,
        *,
        actor_user_id: uuid.UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InstructionSheet:
        """Confirm an instruction sheet (MANAGEMENT or ADMIN only).

        Cannot confirm own instruction sheet.
        AI_DRAFT cannot be auto-confirmed.
        """
        from app.services.audit import AuditService

        if sheet.status != InstructionStatus.IN_REVIEW:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_STATUS_TRANSITION",
                    "message": "只有等待确认状态的指令单可以被确认",
                    "details": None,
                },
            )

        # Check not confirming own sheet
        if sheet.owner_user_id == actor_user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "HUMAN_CONFIRMATION_REQUIRED",
                    "message": "不能确认自己负责的指令单",
                    "details": None,
                },
            )

        # Load current version to check AI_DRAFT
        if sheet.current_version_id:
            ver_result = await db.execute(
                select(InstructionVersion).where(
                    InstructionVersion.id == sheet.current_version_id
                )
            )
            cur_ver = ver_result.scalar_one_or_none()
            if cur_ver and cur_ver.version_origin == VersionOrigin.AI_DRAFT:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "HUMAN_CONFIRMATION_REQUIRED",
                        "message": "AI 草稿必须经过人工确认，不能自动确认",
                        "details": None,
                    },
                )

        old_status = sheet.status
        sheet.status = InstructionStatus.CONFIRMED
        sheet.confirmed_version_id = sheet.current_version_id
        sheet.updated_by = actor_user_id

        record = InstructionReviewRecord(
            instruction_sheet_id=sheet.id,
            instruction_version_id=sheet.current_version_id,
            action=ReviewAction.CONFIRMED,
            from_status=old_status.value,
            to_status=InstructionStatus.CONFIRMED.value,
            actor_user_id=actor_user_id,
        )
        db.add(record)

        await AuditService.log(
            db,
            action="INSTRUCTION_CONFIRMED",
            summary=f"确认指令单：{sheet.instruction_no}",
            actor_user_id=actor_user_id,
            resource_type="instruction_sheet",
            resource_id=str(sheet.id),
            before_data={"status": old_status.value},
            after_data={"status": InstructionStatus.CONFIRMED.value},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return sheet

    @staticmethod
    async def reject(
        db: AsyncSession,
        sheet: InstructionSheet,
        comment: str,
        *,
        actor_user_id: uuid.UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InstructionSheet:
        """Reject an instruction sheet (MANAGEMENT or ADMIN only). Must provide comment."""
        from app.services.audit import AuditService

        if sheet.status != InstructionStatus.IN_REVIEW:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_STATUS_TRANSITION",
                    "message": "只有等待确认状态的指令单可以被驳回",
                    "details": None,
                },
            )

        if not comment or not comment.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "REVIEW_COMMENT_REQUIRED",
                    "message": "驳回必须填写意见",
                    "details": None,
                },
            )

        old_status = sheet.status
        sheet.status = InstructionStatus.REJECTED
        sheet.updated_by = actor_user_id

        record = InstructionReviewRecord(
            instruction_sheet_id=sheet.id,
            instruction_version_id=sheet.current_version_id,
            action=ReviewAction.REJECTED,
            from_status=old_status.value,
            to_status=InstructionStatus.REJECTED.value,
            comment=comment.strip(),
            actor_user_id=actor_user_id,
        )
        db.add(record)

        await AuditService.log(
            db,
            action="INSTRUCTION_REJECTED",
            summary=f"驳回指令单：{sheet.instruction_no}，意见：{comment.strip()[:200]}",
            actor_user_id=actor_user_id,
            resource_type="instruction_sheet",
            resource_id=str(sheet.id),
            before_data={"status": old_status.value},
            after_data={"status": InstructionStatus.REJECTED.value, "comment": comment.strip()},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return sheet

    @staticmethod
    async def start_revision(
        db: AsyncSession,
        sheet: InstructionSheet,
        *,
        actor_user_id: uuid.UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InstructionVersion:
        """Start a revision from the confirmed version.

        Creates a new version with REVISION_COPY origin, based on the confirmed version.
        """
        from app.services.audit import AuditService

        if sheet.status != InstructionStatus.CONFIRMED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_STATUS_TRANSITION",
                    "message": "只有已确认状态的指令单可以创建修订",
                    "details": None,
                },
            )

        if not sheet.confirmed_version_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INSTRUCTION_NOT_READY",
                    "message": "指令单没有已确认版本",
                    "details": None,
                },
            )

        # Load confirmed version
        conf_ver = await db.execute(
            select(InstructionVersion).where(
                InstructionVersion.id == sheet.confirmed_version_id
            )
        )
        confirmed = conf_ver.scalar_one()

        # Load confirmed version's sizes and materials
        conf_sizes = await InstructionService.get_version_sizes(db, confirmed.id)
        conf_materials = await InstructionService.get_version_materials(db, confirmed.id)

        # Figure next version number
        max_v = await db.execute(
            select(func.max(InstructionVersion.version_number)).where(
                InstructionVersion.instruction_sheet_id == sheet.id
            )
        )
        version_number = (max_v.scalar() or 0) + 1

        # Create new version as copy of confirmed
        new_version = await InstructionService._create_version_internal(
            db,
            sheet=sheet,
            version_number=version_number,
            version_origin=VersionOrigin.REVISION_COPY,
            based_on_version_id=confirmed.id,
            snapshot_customer_code=confirmed.customer_code_snapshot,
            snapshot_customer_name=confirmed.customer_name_snapshot,
            snapshot_customer_style_no=confirmed.customer_style_no_snapshot,
            snapshot_internal_style_no=confirmed.internal_style_no_snapshot,
            product_name=confirmed.product_name,
            product_category=confirmed.product_category,
            season=confirmed.season,
            color_description=confirmed.color_description,
            total_quantity=confirmed.total_quantity,
            size_system=confirmed.size_system,
            sample_purpose=confirmed.sample_purpose,
            upper_requirements=confirmed.upper_requirements,
            lining_requirements=confirmed.lining_requirements,
            bottom_requirements=confirmed.bottom_requirements,
            workmanship_requirements=confirmed.workmanship_requirements,
            packaging_requirements=confirmed.packaging_requirements,
            other_requirements=confirmed.other_requirements,
            outsole_source_type=confirmed.outsole_source_type,
            outsole_supplier_name=confirmed.outsole_supplier_name,
            outsole_mold_notes=confirmed.outsole_mold_notes,
            customer_material_notes=confirmed.customer_material_notes,
            sizes=[SizeAllocationInput(size_label=s.size_label.strip(), quantity=s.quantity, sort_order=s.sort_order) for s in conf_sizes],
            materials=[
                MaterialRequirementInput(
                    material_category=m.material_category,
                    material_name=m.material_name,
                    color=m.color,
                    specification=m.specification,
                    supplier_source=m.supplier_source,
                    supplier_name=m.supplier_name,
                    unit=m.unit,
                    estimated_usage=m.estimated_usage,
                    required_quantity=m.required_quantity,
                    customer_supplied=m.customer_supplied,
                    notes=m.notes,
                    sort_order=m.sort_order,
                )
                for m in conf_materials
            ],
            created_by=actor_user_id,
        )

        old_status = sheet.status
        sheet.status = InstructionStatus.REVISING
        sheet.current_version_id = new_version.id
        sheet.updated_by = actor_user_id

        record = InstructionReviewRecord(
            instruction_sheet_id=sheet.id,
            instruction_version_id=new_version.id,
            action=ReviewAction.REVISION_STARTED,
            from_status=old_status.value,
            to_status=InstructionStatus.REVISING.value,
            actor_user_id=actor_user_id,
        )
        db.add(record)

        await AuditService.log(
            db,
            action="INSTRUCTION_REVISION_STARTED",
            summary=f"创建指令单修订：{sheet.instruction_no}，新版本v{version_number}",
            actor_user_id=actor_user_id,
            resource_type="instruction_sheet",
            resource_id=str(sheet.id),
            before_data={"status": old_status.value, "confirmed_version_id": str(sheet.confirmed_version_id)},
            after_data={"status": InstructionStatus.REVISING.value, "new_version": version_number},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return new_version

    @staticmethod
    async def cancel(
        db: AsyncSession,
        sheet: InstructionSheet,
        *,
        actor_user_id: uuid.UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InstructionSheet:
        """Cancel an instruction sheet. CANCELLED is irreversible."""
        from app.services.audit import AuditService

        if sheet.status == InstructionStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INSTRUCTION_CANCELLED",
                    "message": "指令单已取消，不可重复操作",
                    "details": None,
                },
            )

        allowed = ALLOWED_TRANSITIONS_IS.get(sheet.status, set())
        if InstructionStatus.CANCELLED not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_STATUS_TRANSITION",
                    "message": f"当前状态「{STATUS_LABELS_IS[sheet.status]}」不允许取消",
                    "details": None,
                },
            )

        old_status = sheet.status
        sheet.status = InstructionStatus.CANCELLED
        sheet.updated_by = actor_user_id

        record = InstructionReviewRecord(
            instruction_sheet_id=sheet.id,
            instruction_version_id=sheet.current_version_id,
            action=ReviewAction.CANCELLED,
            from_status=old_status.value,
            to_status=InstructionStatus.CANCELLED.value,
            actor_user_id=actor_user_id,
        )
        db.add(record)

        await AuditService.log(
            db,
            action="INSTRUCTION_CANCELLED",
            summary=f"取消指令单：{sheet.instruction_no}",
            actor_user_id=actor_user_id,
            resource_type="instruction_sheet",
            resource_id=str(sheet.id),
            before_data={"status": old_status.value},
            after_data={"status": InstructionStatus.CANCELLED.value},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return sheet

    # ============ Version Comparison ============

    @staticmethod
    async def compare_versions(
        db: AsyncSession,
        sheet_id: uuid.UUID,
        from_version_id: uuid.UUID,
        to_version_id: uuid.UUID,
    ) -> dict:
        """Compare two versions of the same instruction sheet.

        Returns changed fields, sizes, and materials differences.
        """
        # Load both versions
        v1 = await InstructionService.get_version(db, sheet_id, from_version_id)
        v2 = await InstructionService.get_version(db, sheet_id, to_version_id)

        # Ensure they belong to the same sheet
        if v1.instruction_sheet_id != sheet_id or v2.instruction_sheet_id != sheet_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "两个版本必须属于同一指令单",
                    "details": None,
                },
            )

        # Compare text fields
        FIELDS_TO_COMPARE = [
            ("product_name", "产品名称"),
            ("product_category", "产品类别"),
            ("season", "开发季"),
            ("color_description", "颜色说明"),
            ("total_quantity", "总数量"),
            ("size_system", "尺码体系"),
            ("sample_purpose", "样品用途"),
            ("upper_requirements", "面部要求"),
            ("lining_requirements", "内里要求"),
            ("bottom_requirements", "底部要求"),
            ("workmanship_requirements", "工艺要求"),
            ("packaging_requirements", "包装要求"),
            ("other_requirements", "其他要求"),
            ("outsole_source_type", "大底来源类型"),
            ("outsole_supplier_name", "大底供应商"),
            ("outsole_mold_notes", "开模说明"),
            ("customer_material_notes", "客户材料备注"),
        ]

        changed_fields = []
        for field, label in FIELDS_TO_COMPARE:
            old_val = getattr(v1, field, None)
            new_val = getattr(v2, field, None)

            if old_val is not None and hasattr(old_val, 'value'):
                old_val = old_val.value
            if new_val is not None and hasattr(new_val, 'value'):
                new_val = new_val.value

            old_str = str(old_val) if old_val is not None else ""
            new_str = str(new_val) if new_val is not None else ""

            if old_str != new_str:
                changed_fields.append({
                    "field": field,
                    "label": label,
                    "old_value": old_str if old_str else None,
                    "new_value": new_str if new_str else None,
                })

        # Compare sizes
        v1_sizes = await InstructionService.get_version_sizes(db, v1.id)
        v2_sizes = await InstructionService.get_version_sizes(db, v2.id)

        v1_size_map = {s.size_label: s for s in v1_sizes}
        v2_size_map = {s.size_label: s for s in v2_sizes}

        sizes_added = []
        sizes_removed = []
        sizes_changed = []

        for label, s in v2_size_map.items():
            if label not in v1_size_map:
                sizes_added.append(InstructionService._size_to_dict(s))
            elif v1_size_map[label].quantity != s.quantity:
                sizes_changed.append({
                    "size_label": label,
                    "old_quantity": v1_size_map[label].quantity,
                    "new_quantity": s.quantity,
                })

        for label, s in v1_size_map.items():
            if label not in v2_size_map:
                sizes_removed.append(InstructionService._size_to_dict(s))

        # Compare materials
        v1_mats = await InstructionService.get_version_materials(db, v1.id)
        v2_mats = await InstructionService.get_version_materials(db, v2.id)

        v1_mat_by_id = {}
        v1_mat_by_key = {}
        for m in v1_mats:
            key = f"{m.material_category.value}:{m.material_name}:{m.color or ''}"
            v1_mat_by_key[key] = m

        v2_mat_by_key = {}
        for m in v2_mats:
            key = f"{m.material_category.value}:{m.material_name}:{m.color or ''}"
            v2_mat_by_key[key] = m

        materials_added = []
        materials_removed = []
        materials_changed = []

        for key, m in v2_mat_by_key.items():
            if key not in v1_mat_by_key:
                materials_added.append(InstructionService._material_to_dict(m))
            else:
                old_m = v1_mat_by_key[key]
                diffs = {}
                for attr in ["specification", "supplier_source", "supplier_name",
                            "unit", "estimated_usage", "required_quantity",
                            "customer_supplied"]:
                    old_val = getattr(old_m, attr)
                    new_val = getattr(m, attr)
                    if hasattr(old_val, 'value'):
                        old_val = old_val.value
                    if hasattr(new_val, 'value'):
                        new_val = new_val.value
                    if str(old_val) != str(new_val):
                        diffs[attr] = {"old": str(old_val), "new": str(new_val)}
                if diffs:
                    materials_changed.append({
                        "material_category": m.material_category.value,
                        "material_name": m.material_name,
                        "color": m.color,
                        "changes": diffs,
                    })

        for key, m in v1_mat_by_key.items():
            if key not in v2_mat_by_key:
                materials_removed.append(InstructionService._material_to_dict(m))

        return {
            "from_version_id": str(v1.id),
            "from_version_number": v1.version_number,
            "to_version_id": str(v2.id),
            "to_version_number": v2.version_number,
            "changed_fields": changed_fields,
            "sizes_added": sizes_added,
            "sizes_removed": sizes_removed,
            "sizes_changed": sizes_changed,
            "materials_added": materials_added,
            "materials_removed": materials_removed,
            "materials_changed": materials_changed,
        }

    @staticmethod
    def _size_to_dict(s: InstructionSizeAllocation) -> dict:
        return {"id": str(s.id), "size_label": s.size_label, "quantity": s.quantity, "sort_order": s.sort_order}

    @staticmethod
    def _material_to_dict(m: InstructionMaterialRequirement) -> dict:
        return {
            "id": str(m.id),
            "material_category": m.material_category.value,
            "material_category_label": CATEGORY_LABELS.get(m.material_category, m.material_category.value),
            "material_name": m.material_name,
            "color": m.color,
            "specification": m.specification,
            "supplier_source": m.supplier_source.value,
            "supplier_source_label": SUPPLIER_SOURCE_LABELS.get(m.supplier_source, m.supplier_source.value),
            "supplier_name": m.supplier_name,
            "unit": m.unit,
            "estimated_usage": m.estimated_usage,
            "required_quantity": m.required_quantity,
            "customer_supplied": m.customer_supplied,
            "notes": m.notes,
            "sort_order": m.sort_order,
        }

    # ============ Response Serialization ============

    @staticmethod
    async def version_to_response(
        db: AsyncSession,
        version: InstructionVersion,
    ) -> dict:
        """Convert an InstructionVersion to a response dict with sizes and materials."""
        sizes = await InstructionService.get_version_sizes(db, version.id)
        materials = await InstructionService.get_version_materials(db, version.id)

        # Resolve creator name
        creator_name = None
        if version.created_by:
            user_result = await db.execute(
                select(User.display_name).where(User.id == version.created_by)
            )
            creator_name = user_result.scalar_one_or_none()

        # Resolve based_on version number
        based_on_number = None
        if version.based_on_version_id:
            based_result = await db.execute(
                select(InstructionVersion.version_number).where(
                    InstructionVersion.id == version.based_on_version_id
                )
            )
            based_on_number = based_result.scalar_one_or_none()

        return {
            "id": str(version.id),
            "instruction_sheet_id": str(version.instruction_sheet_id),
            "version_number": version.version_number,
            "version_origin": version.version_origin.value,
            "based_on_version_id": str(version.based_on_version_id) if version.based_on_version_id else None,
            "based_on_version_number": based_on_number,
            "customer_code_snapshot": version.customer_code_snapshot,
            "customer_name_snapshot": version.customer_name_snapshot,
            "customer_style_no_snapshot": version.customer_style_no_snapshot,
            "internal_style_no_snapshot": version.internal_style_no_snapshot,
            "display_style_no": version.display_style_no,
            "product_name": version.product_name,
            "product_category": version.product_category,
            "season": version.season,
            "color_description": version.color_description,
            "total_quantity": version.total_quantity,
            "size_system": version.size_system,
            "sample_purpose": version.sample_purpose,
            "upper_requirements": version.upper_requirements,
            "lining_requirements": version.lining_requirements,
            "bottom_requirements": version.bottom_requirements,
            "workmanship_requirements": version.workmanship_requirements,
            "packaging_requirements": version.packaging_requirements,
            "other_requirements": version.other_requirements,
            "outsole_source_type": version.outsole_source_type.value if version.outsole_source_type else None,
            "outsole_source_label": OUTSOLE_LABELS.get(version.outsole_source_type) if version.outsole_source_type else None,
            "outsole_supplier_name": version.outsole_supplier_name,
            "outsole_mold_notes": version.outsole_mold_notes,
            "customer_material_notes": version.customer_material_notes,
            "created_by": str(version.created_by) if version.created_by else None,
            "created_by_name": creator_name,
            "created_at": version.created_at.isoformat() if version.created_at else None,
            "sizes": [
                {"id": str(s.id), "size_label": s.size_label, "quantity": s.quantity, "sort_order": s.sort_order}
                for s in sizes
            ],
            "materials": [
                InstructionService._material_to_dict(m)
                for m in materials
            ],
            "total_size_quantity": sum(s.quantity for s in sizes),
        }

    @staticmethod
    async def sheet_to_brief(db: AsyncSession, sheet: InstructionSheet) -> dict:
        """Convert a sheet to a brief response dict."""
        # Load version numbers
        cur_ver_num = None
        conf_ver_num = None
        total_qty = None
        ver_origin = None

        if sheet.current_version_id:
            result = await db.execute(
                select(InstructionVersion).where(
                    InstructionVersion.id == sheet.current_version_id
                )
            )
            cv = result.scalar_one_or_none()
            if cv:
                cur_ver_num = cv.version_number
                total_qty = cv.total_quantity
                ver_origin = cv.version_origin.value

        if sheet.confirmed_version_id:
            result = await db.execute(
                select(InstructionVersion.version_number).where(
                    InstructionVersion.id == sheet.confirmed_version_id
                )
            )
            conf_ver_num = result.scalar_one_or_none()

        # Resolve owner name
        owner_name = None
        if sheet.owner_user_id:
            user_result = await db.execute(
                select(User.display_name).where(User.id == sheet.owner_user_id)
            )
            owner_name = user_result.scalar_one_or_none()

        # Resolve customer info and display style_no
        cust_name = sheet.customer.name if sheet.customer else None
        cust_code = sheet.customer.customer_code if sheet.customer else None

        dev = sheet.development_item
        display_style = ""
        if dev:
            display_style = dev.display_style_no

        return {
            "id": str(sheet.id),
            "instruction_no": sheet.instruction_no,
            "development_item_id": str(sheet.development_item_id),
            "customer_id": str(sheet.customer_id),
            "customer_name": cust_name,
            "customer_code": cust_code,
            "display_style_no": display_style,
            "owner_user_id": str(sheet.owner_user_id) if sheet.owner_user_id else None,
            "owner_display_name": owner_name,
            "status": sheet.status.value,
            "status_label": STATUS_LABELS_IS.get(sheet.status, sheet.status.value),
            "current_version_number": cur_ver_num,
            "confirmed_version_number": conf_ver_num,
            "total_quantity": total_qty,
            "version_origin": ver_origin,
            "created_at": sheet.created_at.isoformat() if sheet.created_at else None,
            "updated_at": sheet.updated_at.isoformat() if sheet.updated_at else None,
        }

    @staticmethod
    async def review_to_response(db: AsyncSession, record: InstructionReviewRecord) -> dict:
        """Convert a review record to a response dict."""
        actor_name = None
        if record.actor_user_id:
            user_result = await db.execute(
                select(User.display_name).where(User.id == record.actor_user_id)
            )
            actor_name = user_result.scalar_one_or_none()

        ver_num = None
        if record.instruction_version_id:
            ver_result = await db.execute(
                select(InstructionVersion.version_number).where(
                    InstructionVersion.id == record.instruction_version_id
                )
            )
            ver_num = ver_result.scalar_one_or_none()

        return {
            "id": str(record.id),
            "instruction_sheet_id": str(record.instruction_sheet_id),
            "instruction_version_id": str(record.instruction_version_id) if record.instruction_version_id else None,
            "version_number": ver_num,
            "action": record.action.value,
            "action_label": ACTION_LABELS.get(record.action, record.action.value),
            "from_status": record.from_status,
            "to_status": record.to_status,
            "comment": record.comment,
            "actor_user_id": str(record.actor_user_id) if record.actor_user_id else None,
            "actor_display_name": actor_name,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        }
