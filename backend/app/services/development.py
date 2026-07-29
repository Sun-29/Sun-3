"""Development item and source management service."""

import uuid
from datetime import datetime, timezone
from typing import Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.customer import Customer
from app.models.development_item import STATUS_LABELS, DevelopmentItem, DevelopmentStatus
from app.models.development_source import DevelopmentSource, SourceType
from app.models.user import User


# Valid status transitions
ALLOWED_TRANSITIONS: dict[DevelopmentStatus, set[DevelopmentStatus]] = {
    DevelopmentStatus.DRAFT: {
        DevelopmentStatus.PENDING_CONFIRMATION,
        DevelopmentStatus.CANCELLED,
    },
    DevelopmentStatus.PENDING_CONFIRMATION: {
        DevelopmentStatus.DRAFT,
        DevelopmentStatus.READY_FOR_INSTRUCTION,
        DevelopmentStatus.ON_HOLD,
    },
    DevelopmentStatus.READY_FOR_INSTRUCTION: {
        DevelopmentStatus.ON_HOLD,
    },
    DevelopmentStatus.ON_HOLD: {
        DevelopmentStatus.PENDING_CONFIRMATION,
        DevelopmentStatus.CANCELLED,
    },
    DevelopmentStatus.CANCELLED: set(),
}


class DevelopmentService:
    """Handles development item and source management."""

    # ============ Development Items ============

    @staticmethod
    async def list_items(
        db: AsyncSession,
        *,
        page: int = 1,
        page_size: int = 20,
        customer_id: Optional[str] = None,
        owner_user_id: Optional[str] = None,
        status: Optional[DevelopmentStatus] = None,
        keyword: Optional[str] = None,
        target_date_from: Optional[str] = None,
        target_date_to: Optional[str] = None,
        blocked_only: bool = False,
    ) -> tuple[Sequence[DevelopmentItem], int]:
        """List development items with pagination and filtering."""
        # Build filters as a reusable list of where clauses
        filters = [DevelopmentItem.deleted_at.is_(None)]

        if customer_id:
            try:
                cid = uuid.UUID(customer_id)
                filters.append(DevelopmentItem.customer_id == cid)
            except ValueError:
                pass

        if owner_user_id:
            try:
                oid = uuid.UUID(owner_user_id)
                filters.append(DevelopmentItem.owner_user_id == oid)
            except ValueError:
                pass

        if status:
            filters.append(DevelopmentItem.status == status)

        if keyword:
            like_pattern = f"%{keyword}%"
            filters.append(
                (DevelopmentItem.internal_style_no.ilike(like_pattern))
                | (DevelopmentItem.customer_style_no.ilike(like_pattern))
                | (DevelopmentItem.product_name.ilike(like_pattern))
            )

        if target_date_from:
            try:
                from_date = datetime.fromisoformat(target_date_from)
                filters.append(DevelopmentItem.target_date >= from_date)
            except ValueError:
                pass

        if target_date_to:
            try:
                to_date = datetime.fromisoformat(target_date_to)
                filters.append(DevelopmentItem.target_date <= to_date)
            except ValueError:
                pass

        if blocked_only:
            filters.append(DevelopmentItem.blocked_reason.isnot(None))
            filters.append(DevelopmentItem.blocked_reason != "")

        # Count total using a separate query (no subquery needed)
        count_query = select(func.count()).select_from(DevelopmentItem).where(*filters)
        total_result = await db.execute(count_query)
        total = total_result.scalar() or 0

        # Paginated query with eager loading
        query = (
            select(DevelopmentItem)
            .options(selectinload(DevelopmentItem.customer))
            .where(*filters)
            .order_by(DevelopmentItem.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        result = await db.execute(query)
        items = result.scalars().all()

        return items, total

    @staticmethod
    async def get_item_by_id(db: AsyncSession, item_id: uuid.UUID) -> DevelopmentItem:
        """Get a non-deleted development item by ID. Raises 404 if not found."""
        result = await db.execute(
            select(DevelopmentItem)
            .options(selectinload(DevelopmentItem.customer))
            .where(DevelopmentItem.id == item_id)
            .where(DevelopmentItem.deleted_at.is_(None))
        )
        item = result.scalar_one_or_none()
        if item is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "DEVELOPMENT_NOT_FOUND",
                    "message": "开发款不存在",
                    "details": None,
                },
            )
        return item

    @staticmethod
    async def create_item(
        db: AsyncSession,
        *,
        customer_id: uuid.UUID,
        internal_style_no: str,
        customer_style_no: Optional[str] = None,
        product_name: Optional[str] = None,
        product_category: Optional[str] = None,
        season: Optional[str] = None,
        color_description: Optional[str] = None,
        sample_quantity: int = 1,
        requirements_summary: Optional[str] = None,
        source_received_at: Optional[datetime] = None,
        target_date: Optional[datetime] = None,
        owner_user_id: Optional[uuid.UUID] = None,
        created_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> DevelopmentItem:
        """Create a new development item."""
        from app.services.audit import AuditService

        # Validate customer exists and is active
        cust_result = await db.execute(
            select(Customer).where(
                Customer.id == customer_id,
                Customer.deleted_at.is_(None),
            )
        )
        customer = cust_result.scalar_one_or_none()
        if customer is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "CUSTOMER_NOT_FOUND",
                    "message": "指定的客户不存在",
                    "details": None,
                },
            )

        # Normalize internal_style_no
        normalized_internal = internal_style_no.strip().upper()
        if not normalized_internal:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "内部款号不能为空",
                    "details": None,
                },
            )

        # Normalize customer_style_no (keep original case, just strip)
        normalized_customer_style = customer_style_no.strip() if customer_style_no else None
        if normalized_customer_style == "":
            normalized_customer_style = None

        # Check internal_style_no uniqueness (excluding soft-deleted)
        existing = await db.execute(
            select(DevelopmentItem).where(
                DevelopmentItem.internal_style_no == normalized_internal,
                DevelopmentItem.deleted_at.is_(None),
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "STYLE_NO_EXISTS",
                    "message": "内部款号已存在",
                    "details": None,
                },
            )

        # Check customer_style_no uniqueness within same customer
        if normalized_customer_style:
            dup_result = await db.execute(
                select(DevelopmentItem).where(
                    DevelopmentItem.customer_id == customer_id,
                    DevelopmentItem.customer_style_no == normalized_customer_style,
                    DevelopmentItem.deleted_at.is_(None),
                )
            )
            if dup_result.scalar_one_or_none() is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "CUSTOMER_STYLE_NO_EXISTS",
                        "message": "该客户下客户款号已存在",
                        "details": None,
                    },
                )

        # Validate owner_user_id
        if owner_user_id is not None:
            owner_result = await db.execute(
                select(User).where(
                    User.id == owner_user_id,
                    User.deleted_at.is_(None),
                    User.is_active.is_(True),
                )
            )
            if owner_result.scalar_one_or_none() is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "VALIDATION_ERROR",
                        "message": "指定的负责人不存在或已停用",
                        "details": None,
                    },
                )

        if sample_quantity < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "样品数量必须大于0",
                    "details": None,
                },
            )

        item = DevelopmentItem(
            customer_id=customer_id,
            internal_style_no=normalized_internal,
            customer_style_no=normalized_customer_style,
            product_name=product_name.strip() if product_name else None,
            product_category=product_category.strip() if product_category else None,
            season=season.strip() if season else None,
            color_description=color_description.strip() if color_description else None,
            sample_quantity=sample_quantity,
            requirements_summary=requirements_summary,
            source_received_at=source_received_at,
            target_date=target_date,
            owner_user_id=owner_user_id,
            status=DevelopmentStatus.DRAFT,
            created_by=created_by,
            updated_by=created_by,
        )
        db.add(item)
        await db.flush()

        # Reload with customer eagerly loaded for async safety
        reloaded = await db.execute(
            select(DevelopmentItem)
            .options(selectinload(DevelopmentItem.customer))
            .where(DevelopmentItem.id == item.id)
        )
        item = reloaded.scalar_one()

        after_data = DevelopmentService._item_to_audit_dict(item)
        await AuditService.log(
            db,
            action="DEVELOPMENT_CREATED",
            summary=f"创建开发款：{item.internal_style_no}，客户：{customer.name}",
            actor_user_id=created_by,
            resource_type="development_item",
            resource_id=str(item.id),
            after_data=after_data,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return item

    @staticmethod
    async def update_item(
        db: AsyncSession,
        item: DevelopmentItem,
        *,
        customer_style_no: Optional[str] = None,
        internal_style_no: Optional[str] = None,
        product_name: Optional[str] = None,
        product_category: Optional[str] = None,
        season: Optional[str] = None,
        color_description: Optional[str] = None,
        sample_quantity: Optional[int] = None,
        requirements_summary: Optional[str] = None,
        source_received_at: Optional[datetime] = None,
        target_date: Optional[datetime] = None,
        owner_user_id: Optional[uuid.UUID] = None,
        blocked_reason: Optional[str] = None,
        fields_set: set[str] | None = None,
        updated_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> DevelopmentItem:
        """Update a development item's fields. Does NOT change status."""
        from app.services.audit import AuditService

        before = DevelopmentService._item_to_audit_dict(item)
        changes: list[str] = []

        def provided(field: str, value: object) -> bool:
            return field in fields_set if fields_set is not None else value is not None

        if provided("customer_style_no", customer_style_no):
            new_val = customer_style_no.strip() if customer_style_no else None
            if new_val == "":
                new_val = None
            if new_val != item.customer_style_no:
                # Check uniqueness within the same customer
                if new_val is not None:
                    dup_result = await db.execute(
                        select(DevelopmentItem).where(
                            DevelopmentItem.customer_id == item.customer_id,
                            DevelopmentItem.customer_style_no == new_val,
                            DevelopmentItem.id != item.id,
                            DevelopmentItem.deleted_at.is_(None),
                        )
                    )
                    if dup_result.scalar_one_or_none() is not None:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail={
                                "code": "CUSTOMER_STYLE_NO_EXISTS",
                                "message": "该客户下客户款号已存在",
                                "details": None,
                            },
                        )
                changes.append("customer_style_no updated")
                item.customer_style_no = new_val

        if provided("internal_style_no", internal_style_no):
            new_val = internal_style_no.strip().upper() if internal_style_no else ""
            if not new_val:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "VALIDATION_ERROR",
                        "message": "内部款号不能为空",
                        "details": None,
                    },
                )
            if new_val != item.internal_style_no:
                # Check uniqueness
                dup_result = await db.execute(
                    select(DevelopmentItem).where(
                        DevelopmentItem.internal_style_no == new_val,
                        DevelopmentItem.id != item.id,
                        DevelopmentItem.deleted_at.is_(None),
                    )
                )
                if dup_result.scalar_one_or_none() is not None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail={
                            "code": "STYLE_NO_EXISTS",
                            "message": "内部款号已存在",
                            "details": None,
                        },
                    )
                changes.append(f"internal_style_no: {item.internal_style_no} -> {new_val}")
                item.internal_style_no = new_val

        if provided("product_name", product_name):
            new_val = product_name.strip() if product_name else None
            if new_val != item.product_name:
                changes.append("product_name updated")
                item.product_name = new_val

        if provided("product_category", product_category):
            new_val = product_category.strip() if product_category else None
            if new_val != item.product_category:
                changes.append("product_category updated")
                item.product_category = new_val

        if provided("season", season):
            new_val = season.strip() if season else None
            if new_val != item.season:
                changes.append("season updated")
                item.season = new_val

        if provided("color_description", color_description):
            new_val = color_description.strip() if color_description else None
            if new_val != item.color_description:
                changes.append("color_description updated")
                item.color_description = new_val

        if provided("sample_quantity", sample_quantity):
            if sample_quantity is None or sample_quantity < 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "VALIDATION_ERROR",
                        "message": "样品数量必须大于0",
                        "details": None,
                    },
                )
            if sample_quantity != item.sample_quantity:
                changes.append(f"sample_quantity: {item.sample_quantity} -> {sample_quantity}")
                item.sample_quantity = sample_quantity

        if provided("requirements_summary", requirements_summary):
            if requirements_summary != item.requirements_summary:
                changes.append("requirements_summary updated")
                item.requirements_summary = requirements_summary

        if provided("source_received_at", source_received_at):
            changes.append("source_received_at updated")
            item.source_received_at = source_received_at

        if provided("target_date", target_date):
            changes.append("target_date updated")
            item.target_date = target_date

        if provided("owner_user_id", owner_user_id):
            if owner_user_id != item.owner_user_id:
                # Validate owner
                if owner_user_id is not None:
                    owner_result = await db.execute(
                        select(User).where(
                            User.id == owner_user_id,
                            User.deleted_at.is_(None),
                            User.is_active.is_(True),
                        )
                    )
                    if owner_result.scalar_one_or_none() is None:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail={
                                "code": "VALIDATION_ERROR",
                                "message": "指定的负责人不存在或已停用",
                                "details": None,
                            },
                        )
                changes.append("owner_user_id updated")
                item.owner_user_id = owner_user_id

        if provided("blocked_reason", blocked_reason):
            if blocked_reason != item.blocked_reason:
                changes.append("blocked_reason updated")
                item.blocked_reason = blocked_reason if blocked_reason else None

        item.updated_by = updated_by

        if changes:
            after = DevelopmentService._item_to_audit_dict(item)
            await AuditService.log(
                db,
                action="DEVELOPMENT_UPDATED",
                summary=f"更新开发款：{item.internal_style_no}，变更：{'; '.join(changes)}",
                actor_user_id=updated_by,
                resource_type="development_item",
                resource_id=str(item.id),
                before_data=before,
                after_data=after,
                ip_address=ip_address,
                user_agent=user_agent,
            )

        await db.flush()
        return item

    @staticmethod
    async def change_status(
        db: AsyncSession,
        item: DevelopmentItem,
        new_status: DevelopmentStatus,
        *,
        blocked_reason: Optional[str] = None,
        actor_user_id: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> DevelopmentItem:
        """Change the development item status with transition validation."""
        from app.services.audit import AuditService

        if item.deleted_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "DEVELOPMENT_DELETED",
                    "message": "已删除的开发款不能变更状态",
                    "details": None,
                },
            )

        if item.status == DevelopmentStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "DEVELOPMENT_CANCELLED",
                    "message": "已取消的开发款不能变更状态",
                    "details": None,
                },
            )

        allowed = ALLOWED_TRANSITIONS.get(item.status, set())
        if new_status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_STATUS_TRANSITION",
                    "message": (
                        f"不允许从「{STATUS_LABELS.get(item.status, item.status.value)}」"
                        f"转换为「{STATUS_LABELS.get(new_status, new_status.value)}」"
                    ),
                    "details": None,
                },
            )

        # Validate that the item is complete enough for PENDING_CONFIRMATION
        if new_status == DevelopmentStatus.PENDING_CONFIRMATION:
            if not item.customer_id or not item.internal_style_no:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "DEVELOPMENT_NOT_READY",
                        "message": "开发款必须填写客户和内部款号才能进入等待确认状态",
                        "details": None,
                    },
                )

        old_status = item.status
        item.status = new_status

        # Update blocked_reason if transitioning to ON_HOLD
        if new_status == DevelopmentStatus.ON_HOLD and blocked_reason:
            item.blocked_reason = blocked_reason.strip()
        elif new_status != DevelopmentStatus.ON_HOLD:
            # Clear blocked_reason when moving out of ON_HOLD
            if old_status == DevelopmentStatus.ON_HOLD:
                item.blocked_reason = None

        item.updated_by = actor_user_id

        await AuditService.log(
            db,
            action="DEVELOPMENT_STATUS_CHANGED",
            summary=(
                f"开发款状态变更：{item.internal_style_no}，"
                f"「{STATUS_LABELS.get(old_status, old_status.value)}」"
                f" → 「{STATUS_LABELS.get(new_status, new_status.value)}」"
            ),
            actor_user_id=actor_user_id,
            resource_type="development_item",
            resource_id=str(item.id),
            before_data={"status": old_status.value, "blocked_reason": item.blocked_reason},
            after_data={"status": new_status.value, "blocked_reason": item.blocked_reason},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return item

    @staticmethod
    async def soft_delete(
        db: AsyncSession,
        item: DevelopmentItem,
        *,
        actor_user_id: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> DevelopmentItem:
        """Soft delete a development item."""
        from app.services.audit import AuditService

        item.deleted_at = datetime.now(timezone.utc)
        item.updated_by = actor_user_id

        await AuditService.log(
            db,
            action="DEVELOPMENT_DELETED",
            summary=f"删除开发款（软删除）：{item.internal_style_no}",
            actor_user_id=actor_user_id,
            resource_type="development_item",
            resource_id=str(item.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return item

    @staticmethod
    def _item_to_audit_dict(item: DevelopmentItem) -> dict:
        """Convert development item to a dictionary for audit logging."""
        return {
            "customer_id": str(item.customer_id) if item.customer_id else None,
            "customer_style_no": item.customer_style_no,
            "internal_style_no": item.internal_style_no,
            "product_name": item.product_name,
            "product_category": item.product_category,
            "season": item.season,
            "color_description": item.color_description,
            "sample_quantity": item.sample_quantity,
            "requirements_summary": item.requirements_summary,
            "source_received_at": item.source_received_at.isoformat() if item.source_received_at else None,
            "target_date": item.target_date.isoformat() if item.target_date else None,
            "owner_user_id": str(item.owner_user_id) if item.owner_user_id else None,
            "status": item.status.value,
            "blocked_reason": item.blocked_reason,
        }

    @staticmethod
    def item_to_response(item: DevelopmentItem) -> dict:
        """Convert a DevelopmentItem model to a safe API response dict."""
        return {
            "id": str(item.id),
            "customer_id": str(item.customer_id) if item.customer_id else None,
            "customer_name": item.customer.name if item.customer else None,
            "customer_code": item.customer.customer_code if item.customer else None,
            "customer_style_no": item.customer_style_no,
            "internal_style_no": item.internal_style_no,
            "display_style_no": item.display_style_no,
            "product_name": item.product_name,
            "product_category": item.product_category,
            "season": item.season,
            "color_description": item.color_description,
            "sample_quantity": item.sample_quantity,
            "requirements_summary": item.requirements_summary,
            "source_received_at": item.source_received_at.isoformat() if item.source_received_at else None,
            "target_date": item.target_date.isoformat() if item.target_date else None,
            "owner_user_id": str(item.owner_user_id) if item.owner_user_id else None,
            "owner_display_name": None,  # Filled by API layer
            "status": item.status.value,
            "status_label": STATUS_LABELS.get(item.status, item.status.value),
            "blocked_reason": item.blocked_reason,
            "is_blocked": bool(item.blocked_reason and item.blocked_reason.strip()),
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None,
        }

    # ============ Development Sources ============

    @staticmethod
    async def list_sources(
        db: AsyncSession,
        item_id: uuid.UUID,
    ) -> Sequence[DevelopmentSource]:
        """List all sources for a development item."""
        result = await db.execute(
            select(DevelopmentSource)
            .where(DevelopmentSource.development_item_id == item_id)
            .order_by(DevelopmentSource.created_at.desc())
        )
        return result.scalars().all()

    @staticmethod
    async def get_source_by_id(
        db: AsyncSession,
        item_id: uuid.UUID,
        source_id: uuid.UUID,
    ) -> DevelopmentSource:
        """Get a single source by ID. Raises 404 if not found."""
        result = await db.execute(
            select(DevelopmentSource).where(
                DevelopmentSource.id == source_id,
                DevelopmentSource.development_item_id == item_id,
            )
        )
        source = result.scalar_one_or_none()
        if source is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "SOURCE_NOT_FOUND",
                    "message": "来源资料不存在",
                    "details": None,
                },
            )
        return source

    @staticmethod
    async def add_source(
        db: AsyncSession,
        item_id: uuid.UUID,
        *,
        source_type: SourceType,
        original_filename: Optional[str] = None,
        storage_path: Optional[str] = None,
        external_reference: Optional[str] = None,
        mime_type: Optional[str] = None,
        file_size: Optional[int] = None,
        notes: Optional[str] = None,
        uploaded_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> DevelopmentSource:
        """Add a source metadata record to a development item."""
        from app.services.audit import AuditService

        # Security: validate storage_path
        if storage_path:
            if ".." in storage_path:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "VALIDATION_ERROR",
                        "message": "文件路径不能包含'..'",
                        "details": None,
                    },
                )
            if storage_path.startswith("/") or (len(storage_path) >= 2 and storage_path[1] == ":"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "VALIDATION_ERROR",
                        "message": "存储路径必须是相对路径",
                        "details": None,
                    },
                )

        source = DevelopmentSource(
            development_item_id=item_id,
            source_type=source_type,
            original_filename=original_filename.strip() if original_filename else None,
            storage_path=storage_path.strip() if storage_path else None,
            external_reference=external_reference.strip() if external_reference else None,
            mime_type=mime_type,
            file_size=file_size,
            notes=notes.strip() if notes else None,
            uploaded_by=uploaded_by,
        )
        db.add(source)
        await db.flush()

        await AuditService.log(
            db,
            action="DEVELOPMENT_SOURCE_ADDED",
            summary=f"添加来源资料：{source_type.value}，开发款ID={item_id}",
            actor_user_id=uploaded_by,
            resource_type="development_source",
            resource_id=str(source.id),
            after_data={
                "source_type": source_type.value,
                "development_item_id": str(item_id),
                "original_filename": source.original_filename,
                "external_reference": source.external_reference,
            },
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return source

    @staticmethod
    async def delete_source(
        db: AsyncSession,
        source: DevelopmentSource,
        *,
        actor_user_id: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> None:
        """Delete a source metadata record."""
        from app.services.audit import AuditService

        source_id = str(source.id)
        item_id = str(source.development_item_id)

        await db.delete(source)

        await AuditService.log(
            db,
            action="DEVELOPMENT_SOURCE_DELETED",
            summary=f"删除来源资料：{source.source_type.value}，开发款ID={item_id}",
            actor_user_id=actor_user_id,
            resource_type="development_source",
            resource_id=source_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()

    @staticmethod
    def source_to_response(source: DevelopmentSource) -> dict:
        """Convert a DevelopmentSource model to a safe API response dict."""
        return {
            "id": str(source.id),
            "development_item_id": str(source.development_item_id),
            "source_type": source.source_type.value,
            "original_filename": source.original_filename,
            "storage_path": source.storage_path,
            "external_reference": source.external_reference,
            "mime_type": source.mime_type,
            "file_size": source.file_size,
            "notes": source.notes,
            "uploaded_by": str(source.uploaded_by) if source.uploaded_by else None,
            "created_at": source.created_at.isoformat() if source.created_at else None,
        }
