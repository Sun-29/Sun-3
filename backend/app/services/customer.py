"""Customer management service."""

import uuid
from typing import Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer
from app.models.user import User


class CustomerService:
    """Handles customer CRUD and management operations."""

    @staticmethod
    async def list_customers(
        db: AsyncSession,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: Optional[str] = None,
        country_region: Optional[str] = None,
        owner_user_id: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> tuple[Sequence[Customer], int]:
        """List customers with pagination and filtering."""
        query = select(Customer).where(Customer.deleted_at.is_(None))

        if keyword:
            like_pattern = f"%{keyword}%"
            query = query.where(
                (Customer.name.ilike(like_pattern))
                | (Customer.customer_code.ilike(like_pattern))
                | (Customer.short_name.ilike(like_pattern))
            )
        if country_region:
            query = query.where(Customer.country_region.ilike(f"%{country_region}%"))
        if owner_user_id:
            try:
                owner_uuid = uuid.UUID(owner_user_id)
                query = query.where(Customer.owner_user_id == owner_uuid)
            except ValueError:
                pass
        if is_active is not None:
            query = query.where(Customer.is_active == is_active)

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await db.execute(count_query)
        total = total_result.scalar() or 0

        # Paginate
        query = query.order_by(Customer.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await db.execute(query)
        customers = result.scalars().all()

        return customers, total

    @staticmethod
    async def get_customer_by_id(db: AsyncSession, customer_id: uuid.UUID) -> Customer:
        """Get a non-deleted customer by ID. Raises 404 if not found."""
        result = await db.execute(
            select(Customer)
            .where(Customer.id == customer_id)
            .where(Customer.deleted_at.is_(None))
        )
        customer = result.scalar_one_or_none()
        if customer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "CUSTOMER_NOT_FOUND",
                    "message": "客户不存在",
                    "details": None,
                },
            )
        return customer

    @staticmethod
    async def create_customer(
        db: AsyncSession,
        *,
        customer_code: str,
        name: str,
        short_name: Optional[str] = None,
        country_region: Optional[str] = None,
        contact_name: Optional[str] = None,
        contact_email: Optional[str] = None,
        contact_phone: Optional[str] = None,
        communication_notes: Optional[str] = None,
        owner_user_id: Optional[uuid.UUID] = None,
        is_active: bool = True,
        created_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Customer:
        """Create a new customer."""
        from app.services.audit import AuditService

        # Normalize customer_code: strip whitespace, uppercase, no spaces
        normalized_code = customer_code.strip().upper()
        if " " in normalized_code:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "客户代码不能包含空格",
                    "details": None,
                },
            )

        # Normalize name: strip whitespace
        normalized_name = name.strip()
        if not normalized_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "VALIDATION_ERROR",
                    "message": "客户名称不能为空",
                    "details": None,
                },
            )

        # Check code uniqueness (including soft-deleted)
        result = await db.execute(
            select(Customer).where(
                Customer.customer_code == normalized_code,
                Customer.deleted_at.is_(None),
            )
        )
        if result.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CUSTOMER_CODE_EXISTS",
                    "message": "客户代码已存在",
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

        customer = Customer(
            customer_code=normalized_code,
            name=normalized_name,
            short_name=short_name.strip() if short_name else None,
            country_region=country_region.strip() if country_region else None,
            contact_name=contact_name.strip() if contact_name else None,
            contact_email=contact_email.strip() if contact_email else None,
            contact_phone=contact_phone.strip() if contact_phone else None,
            communication_notes=communication_notes,
            owner_user_id=owner_user_id,
            is_active=is_active,
            created_by=created_by,
            updated_by=created_by,
        )
        db.add(customer)
        await db.flush()

        after_data = CustomerService._to_audit_dict(customer)
        await AuditService.log(
            db,
            action="CUSTOMER_CREATED",
            summary=f"创建客户：{customer.customer_code} - {customer.name}",
            actor_user_id=created_by,
            resource_type="customer",
            resource_id=str(customer.id),
            after_data=after_data,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return customer

    @staticmethod
    async def update_customer(
        db: AsyncSession,
        customer: Customer,
        *,
        name: Optional[str] = None,
        short_name: Optional[str] = None,
        country_region: Optional[str] = None,
        contact_name: Optional[str] = None,
        contact_email: Optional[str] = None,
        contact_phone: Optional[str] = None,
        communication_notes: Optional[str] = None,
        owner_user_id: Optional[uuid.UUID] = None,
        fields_set: set[str] | None = None,
        updated_by: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Customer:
        """Update a customer's profile."""
        from app.services.audit import AuditService

        before = CustomerService._to_audit_dict(customer)
        changes: list[str] = []

        def provided(field: str, value: object) -> bool:
            return field in fields_set if fields_set is not None else value is not None

        if provided("name", name):
            new_name = name.strip() if name else ""
            if not new_name:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "VALIDATION_ERROR",
                        "message": "客户名称不能为空",
                        "details": None,
                    },
                )
            if new_name != customer.name:
                changes.append(f"name: {customer.name} -> {new_name}")
                customer.name = new_name

        if provided("short_name", short_name):
            new_val = short_name.strip() if short_name else None
            if new_val != customer.short_name:
                changes.append("short_name updated")
                customer.short_name = new_val

        if provided("country_region", country_region):
            new_val = country_region.strip() if country_region else None
            if new_val != customer.country_region:
                changes.append("country_region updated")
                customer.country_region = new_val

        if provided("contact_name", contact_name):
            new_val = contact_name.strip() if contact_name else None
            if new_val != customer.contact_name:
                changes.append("contact_name updated")
                customer.contact_name = new_val

        if provided("contact_email", contact_email):
            new_val = contact_email.strip() if contact_email else None
            if new_val != customer.contact_email:
                changes.append("contact_email updated")
                customer.contact_email = new_val

        if provided("contact_phone", contact_phone):
            new_val = contact_phone.strip() if contact_phone else None
            if new_val != customer.contact_phone:
                changes.append("contact_phone updated")
                customer.contact_phone = new_val

        if provided("communication_notes", communication_notes):
            if communication_notes != customer.communication_notes:
                changes.append("communication_notes updated")
                customer.communication_notes = communication_notes

        if provided("owner_user_id", owner_user_id):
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
            if owner_user_id != customer.owner_user_id:
                changes.append("owner_user_id updated")
                customer.owner_user_id = owner_user_id

        customer.updated_by = updated_by

        if changes:
            after = CustomerService._to_audit_dict(customer)
            await AuditService.log(
                db,
                action="CUSTOMER_UPDATED",
                summary=f"更新客户：{customer.customer_code} - {customer.name}，变更：{'; '.join(changes)}",
                actor_user_id=updated_by,
                resource_type="customer",
                resource_id=str(customer.id),
                before_data=before,
                after_data=after,
                ip_address=ip_address,
                user_agent=user_agent,
            )

        await db.flush()
        return customer

    @staticmethod
    async def set_active(
        db: AsyncSession,
        customer: Customer,
        is_active: bool,
        *,
        actor_user_id: Optional[uuid.UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Customer:
        """Activate or deactivate a customer."""
        from app.services.audit import AuditService

        if customer.is_active == is_active:
            return customer

        customer.is_active = is_active
        customer.updated_by = actor_user_id

        action = "CUSTOMER_ACTIVATED" if is_active else "CUSTOMER_DEACTIVATED"
        summary = (
            f"启用客户：{customer.customer_code} - {customer.name}"
            if is_active
            else f"停用客户：{customer.customer_code} - {customer.name}"
        )

        await AuditService.log(
            db,
            action=action,
            summary=summary,
            actor_user_id=actor_user_id,
            resource_type="customer",
            resource_id=str(customer.id),
            before_data={"is_active": not is_active},
            after_data={"is_active": is_active},
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await db.flush()
        return customer

    @staticmethod
    def _to_audit_dict(customer: Customer) -> dict:
        """Convert customer to a dictionary for audit logging."""
        return {
            "customer_code": customer.customer_code,
            "name": customer.name,
            "short_name": customer.short_name,
            "country_region": customer.country_region,
            "contact_name": customer.contact_name,
            "contact_email": customer.contact_email,
            "contact_phone": customer.contact_phone,
            "communication_notes": customer.communication_notes,
            "owner_user_id": str(customer.owner_user_id) if customer.owner_user_id else None,
            "is_active": customer.is_active,
        }

    @staticmethod
    def customer_to_response(
        customer: Customer,
        include_sensitive: bool = True,
        owner_display_name: Optional[str] = None,
    ) -> dict:
        """Convert a Customer model to a safe API response dict.

        Args:
            customer: The customer model instance.
            include_sensitive: If False, contact fields are omitted.
            owner_display_name: Display name of the owner user.
        """
        base = {
            "id": str(customer.id),
            "customer_code": customer.customer_code,
            "name": customer.name,
            "short_name": customer.short_name,
            "country_region": customer.country_region,
            "is_active": customer.is_active,
            "owner_user_id": str(customer.owner_user_id) if customer.owner_user_id else None,
            "owner_display_name": owner_display_name,
            "created_at": customer.created_at.isoformat() if customer.created_at else None,
            "updated_at": customer.updated_at.isoformat() if customer.updated_at else None,
        }

        if include_sensitive:
            base["contact_name"] = customer.contact_name
            base["contact_email"] = customer.contact_email
            base["contact_phone"] = customer.contact_phone
            base["communication_notes"] = customer.communication_notes

        return base
