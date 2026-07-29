"""Create customers, development items, and development sources.

Revision ID: 20260728_0002
Revises: 20260727_0001
Create Date: 2026-07-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260728_0002"
down_revision: str | None = "20260727_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


development_status = sa.Enum(
    "DRAFT",
    "PENDING_CONFIRMATION",
    "READY_FOR_INSTRUCTION",
    "ON_HOLD",
    "CANCELLED",
    name="development_status",
    native_enum=False,
    create_constraint=True,
)

source_type = sa.Enum(
    "EXCEL",
    "PDF",
    "IMAGE",
    "EMAIL",
    "OTHER",
    name="source_type",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    # ============ customers ============
    op.create_table(
        "customers",
        sa.Column("customer_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("short_name", sa.String(length=100), nullable=True),
        sa.Column("country_region", sa.String(length=100), nullable=True),
        sa.Column("contact_name", sa.String(length=100), nullable=True),
        sa.Column("contact_email", sa.String(length=200), nullable=True),
        sa.Column("contact_phone", sa.String(length=50), nullable=True),
        sa.Column("communication_notes", sa.String(length=2000), nullable=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_customers_customer_code"),
        "customers",
        ["customer_code"],
        unique=True,
    )
    op.create_index(
        op.f("ix_customers_owner_user_id"),
        "customers",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customers_is_active"),
        "customers",
        ["is_active"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customers_name"),
        "customers",
        ["name"],
        unique=False,
    )

    # ============ development_items ============
    op.create_table(
        "development_items",
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("customer_style_no", sa.String(length=128), nullable=True),
        sa.Column("internal_style_no", sa.String(length=128), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=True),
        sa.Column("product_category", sa.String(length=100), nullable=True),
        sa.Column("season", sa.String(length=100), nullable=True),
        sa.Column("color_description", sa.String(length=500), nullable=True),
        sa.Column("sample_quantity", sa.Integer(), nullable=False),
        sa.Column("requirements_summary", sa.String(length=2000), nullable=True),
        sa.Column("source_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("target_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("status", development_status, nullable=False),
        sa.Column("blocked_reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customers.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_development_items_internal_style_no"),
        "development_items",
        ["internal_style_no"],
        unique=True,
    )
    op.create_index(
        op.f("ix_development_items_customer_id"),
        "development_items",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_development_items_owner_user_id"),
        "development_items",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_development_items_status"),
        "development_items",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_development_items_target_date"),
        "development_items",
        ["target_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_development_items_deleted_at"),
        "development_items",
        ["deleted_at"],
        unique=False,
    )

    # Conditional unique index: customer_style_no must be unique per customer
    # only when NOT NULL. PostgreSQL partial unique index handles this correctly.
    op.create_index(
        "uq_development_items_customer_style",
        "development_items",
        ["customer_id", "customer_style_no"],
        unique=True,
        postgresql_where=sa.text("customer_style_no IS NOT NULL"),
    )

    # ============ development_sources ============
    op.create_table(
        "development_sources",
        sa.Column(
            "development_item_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("source_type", source_type, nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("storage_path", sa.String(length=500), nullable=True),
        sa.Column("external_reference", sa.String(length=500), nullable=True),
        sa.Column("mime_type", sa.String(length=100), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column(
            "uploaded_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["development_item_id"],
            ["development_items.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_development_sources_development_item_id"),
        "development_sources",
        ["development_item_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_development_sources_source_type"),
        "development_sources",
        ["source_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_development_sources_source_type"),
        table_name="development_sources",
    )
    op.drop_index(
        op.f("ix_development_sources_development_item_id"),
        table_name="development_sources",
    )
    op.drop_table("development_sources")

    op.drop_index(
        "uq_development_items_customer_style",
        table_name="development_items",
    )
    op.drop_index(
        op.f("ix_development_items_deleted_at"),
        table_name="development_items",
    )
    op.drop_index(
        op.f("ix_development_items_target_date"),
        table_name="development_items",
    )
    op.drop_index(
        op.f("ix_development_items_status"),
        table_name="development_items",
    )
    op.drop_index(
        op.f("ix_development_items_owner_user_id"),
        table_name="development_items",
    )
    op.drop_index(
        op.f("ix_development_items_customer_id"),
        table_name="development_items",
    )
    op.drop_index(
        op.f("ix_development_items_internal_style_no"),
        table_name="development_items",
    )
    op.drop_table("development_items")

    op.drop_index(op.f("ix_customers_name"), table_name="customers")
    op.drop_index(op.f("ix_customers_is_active"), table_name="customers")
    op.drop_index(op.f("ix_customers_owner_user_id"), table_name="customers")
    op.drop_index(op.f("ix_customers_customer_code"), table_name="customers")
    op.drop_table("customers")

    # Drop enum types
    op.execute("DROP TYPE IF EXISTS source_type")
    op.execute("DROP TYPE IF EXISTS development_status")
