"""Create instruction sheets, versions, size allocations, material requirements, and review records.

Revision ID: 20260729_0003
Revises: 20260728_0002
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260729_0003"
down_revision: str | None = "20260728_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


instruction_status = sa.Enum(
    "DRAFT", "IN_REVIEW", "CONFIRMED", "REVISING", "REJECTED", "CANCELLED",
    name="instruction_status",
    native_enum=False,
    create_constraint=True,
)

version_origin = sa.Enum(
    "MANUAL", "DEVELOPMENT_COPY", "AI_DRAFT", "REVISION_COPY",
    name="version_origin",
    native_enum=False,
    create_constraint=True,
)

outsole_source_type = sa.Enum(
    "OWN_MOLD", "CUSTOMER_SUPPLIED", "CUSTOMER_NOMINATED_SUPPLIER", "UNDECIDED",
    name="outsole_source_type",
    native_enum=False,
    create_constraint=True,
)

material_category = sa.Enum(
    "UPPER", "LINING", "INSOLE", "OUTSOLE", "HEEL",
    "HARDWARE", "ACCESSORY", "PACKAGING", "OTHER",
    name="material_category",
    native_enum=False,
    create_constraint=True,
)

supplier_source = sa.Enum(
    "CUSTOMER_SUPPLIED", "CUSTOMER_NOMINATED", "SELF_PURCHASE", "UNDECIDED",
    name="supplier_source",
    native_enum=False,
    create_constraint=True,
)

review_action = sa.Enum(
    "SUBMITTED", "CONFIRMED", "REJECTED", "REVISION_STARTED", "CANCELLED",
    name="review_action",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    # ============ instruction_sheets ============
    op.create_table(
        "instruction_sheets",
        sa.Column("instruction_no", sa.String(length=50), nullable=False),
        sa.Column(
            "development_item_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", instruction_status, nullable=False),
        sa.Column("current_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confirmed_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["development_item_id"], ["development_items.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_instruction_sheets_instruction_no"),
        "instruction_sheets",
        ["instruction_no"],
        unique=True,
    )
    op.create_index(
        op.f("ix_instruction_sheets_development_item_id"),
        "instruction_sheets",
        ["development_item_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_sheets_customer_id"),
        "instruction_sheets",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_sheets_owner_user_id"),
        "instruction_sheets",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_sheets_status"),
        "instruction_sheets",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_sheets_current_version_id"),
        "instruction_sheets",
        ["current_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_sheets_confirmed_version_id"),
        "instruction_sheets",
        ["confirmed_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_sheets_deleted_at"),
        "instruction_sheets",
        ["deleted_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_sheets_created_at"),
        "instruction_sheets",
        ["created_at"],
        unique=False,
    )
    # Conditional unique: one non-deleted instruction sheet per development item
    op.create_index(
        "uq_instruction_sheets_development",
        "instruction_sheets",
        ["development_item_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # ============ instruction_versions ============
    op.create_table(
        "instruction_versions",
        sa.Column(
            "instruction_sheet_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("version_origin", version_origin, nullable=False),
        sa.Column(
            "based_on_version_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("customer_code_snapshot", sa.String(length=64), nullable=False),
        sa.Column("customer_name_snapshot", sa.String(length=200), nullable=False),
        sa.Column("customer_style_no_snapshot", sa.String(length=128), nullable=True),
        sa.Column("internal_style_no_snapshot", sa.String(length=128), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=True),
        sa.Column("product_category", sa.String(length=100), nullable=True),
        sa.Column("season", sa.String(length=100), nullable=True),
        sa.Column("color_description", sa.String(length=500), nullable=True),
        sa.Column("total_quantity", sa.Integer(), nullable=False),
        sa.Column("size_system", sa.String(length=50), nullable=True),
        sa.Column("sample_purpose", sa.String(length=500), nullable=True),
        sa.Column("upper_requirements", sa.String(length=2000), nullable=True),
        sa.Column("lining_requirements", sa.String(length=2000), nullable=True),
        sa.Column("bottom_requirements", sa.String(length=2000), nullable=True),
        sa.Column("workmanship_requirements", sa.String(length=2000), nullable=True),
        sa.Column("packaging_requirements", sa.String(length=2000), nullable=True),
        sa.Column("other_requirements", sa.String(length=2000), nullable=True),
        sa.Column("outsole_source_type", outsole_source_type, nullable=True),
        sa.Column("outsole_supplier_name", sa.String(length=200), nullable=True),
        sa.Column("outsole_mold_notes", sa.String(length=1000), nullable=True),
        sa.Column("customer_material_notes", sa.String(length=2000), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["based_on_version_id"],
            ["instruction_versions.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["instruction_sheet_id"],
            ["instruction_sheets.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_instruction_versions_instruction_sheet_id"),
        "instruction_versions",
        ["instruction_sheet_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_versions_based_on_version_id"),
        "instruction_versions",
        ["based_on_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_versions_created_at"),
        "instruction_versions",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_versions_version_origin"),
        "instruction_versions",
        ["version_origin"],
        unique=False,
    )
    # Unique constraint: sheet + version number
    op.create_index(
        "uq_instruction_versions_sheet_version",
        "instruction_versions",
        ["instruction_sheet_id", "version_number"],
        unique=True,
    )

    # ============ Add FK from instruction_sheets -> instruction_versions ============
    op.create_foreign_key(
        "fk_instruction_sheets_current_version",
        "instruction_sheets",
        "instruction_versions",
        ["current_version_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_instruction_sheets_confirmed_version",
        "instruction_sheets",
        "instruction_versions",
        ["confirmed_version_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # ============ instruction_size_allocations ============
    op.create_table(
        "instruction_size_allocations",
        sa.Column(
            "instruction_version_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("size_label", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["instruction_version_id"],
            ["instruction_versions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_instruction_size_allocations_version_id"),
        "instruction_size_allocations",
        ["instruction_version_id"],
        unique=False,
    )
    op.create_index(
        "uq_size_allocations_version_label",
        "instruction_size_allocations",
        ["instruction_version_id", "size_label"],
        unique=True,
    )

    # ============ instruction_material_requirements ============
    op.create_table(
        "instruction_material_requirements",
        sa.Column(
            "instruction_version_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("material_category", material_category, nullable=False),
        sa.Column("material_name", sa.String(length=200), nullable=False),
        sa.Column("color", sa.String(length=100), nullable=True),
        sa.Column("specification", sa.String(length=500), nullable=True),
        sa.Column("supplier_source", supplier_source, nullable=False),
        sa.Column("supplier_name", sa.String(length=200), nullable=True),
        sa.Column("unit", sa.String(length=20), nullable=True),
        sa.Column("estimated_usage", sa.Float(), nullable=True),
        sa.Column("required_quantity", sa.Float(), nullable=True),
        sa.Column("customer_supplied", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["instruction_version_id"],
            ["instruction_versions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_instruction_materials_version_id"),
        "instruction_material_requirements",
        ["instruction_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_materials_category"),
        "instruction_material_requirements",
        ["material_category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_materials_supplier_source"),
        "instruction_material_requirements",
        ["supplier_source"],
        unique=False,
    )

    # ============ instruction_review_records ============
    op.create_table(
        "instruction_review_records",
        sa.Column(
            "instruction_sheet_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "instruction_version_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("action", review_action, nullable=False),
        sa.Column("from_status", sa.String(length=50), nullable=True),
        sa.Column("to_status", sa.String(length=50), nullable=True),
        sa.Column("comment", sa.String(length=1000), nullable=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["instruction_sheet_id"],
            ["instruction_sheets.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["instruction_version_id"],
            ["instruction_versions.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_instruction_review_records_sheet_id"),
        "instruction_review_records",
        ["instruction_sheet_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_review_records_version_id"),
        "instruction_review_records",
        ["instruction_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_review_records_action"),
        "instruction_review_records",
        ["action"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_review_records_actor_user_id"),
        "instruction_review_records",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instruction_review_records_created_at"),
        "instruction_review_records",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_instruction_review_records_created_at"),
        table_name="instruction_review_records",
    )
    op.drop_index(
        op.f("ix_instruction_review_records_actor_user_id"),
        table_name="instruction_review_records",
    )
    op.drop_index(
        op.f("ix_instruction_review_records_action"),
        table_name="instruction_review_records",
    )
    op.drop_index(
        op.f("ix_instruction_review_records_version_id"),
        table_name="instruction_review_records",
    )
    op.drop_index(
        op.f("ix_instruction_review_records_sheet_id"),
        table_name="instruction_review_records",
    )
    op.drop_table("instruction_review_records")

    op.drop_index(
        op.f("ix_instruction_materials_supplier_source"),
        table_name="instruction_material_requirements",
    )
    op.drop_index(
        op.f("ix_instruction_materials_category"),
        table_name="instruction_material_requirements",
    )
    op.drop_index(
        op.f("ix_instruction_materials_version_id"),
        table_name="instruction_material_requirements",
    )
    op.drop_table("instruction_material_requirements")

    op.drop_index(
        "uq_size_allocations_version_label",
        table_name="instruction_size_allocations",
    )
    op.drop_index(
        op.f("ix_instruction_size_allocations_version_id"),
        table_name="instruction_size_allocations",
    )
    op.drop_table("instruction_size_allocations")

    # Drop FKs from instruction_sheets -> instruction_versions first
    op.drop_constraint(
        "fk_instruction_sheets_confirmed_version",
        "instruction_sheets",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_instruction_sheets_current_version",
        "instruction_sheets",
        type_="foreignkey",
    )

    op.drop_index(
        op.f("ix_instruction_versions_version_origin"),
        table_name="instruction_versions",
    )
    op.drop_index(
        op.f("ix_instruction_versions_created_at"),
        table_name="instruction_versions",
    )
    op.drop_index(
        op.f("ix_instruction_versions_based_on_version_id"),
        table_name="instruction_versions",
    )
    op.drop_index(
        "uq_instruction_versions_sheet_version",
        table_name="instruction_versions",
    )
    op.drop_index(
        op.f("ix_instruction_versions_instruction_sheet_id"),
        table_name="instruction_versions",
    )
    op.drop_table("instruction_versions")

    op.drop_index(
        op.f("ix_instruction_sheets_created_at"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        op.f("ix_instruction_sheets_deleted_at"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        op.f("ix_instruction_sheets_confirmed_version_id"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        op.f("ix_instruction_sheets_current_version_id"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        op.f("ix_instruction_sheets_status"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        op.f("ix_instruction_sheets_owner_user_id"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        op.f("ix_instruction_sheets_customer_id"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        op.f("ix_instruction_sheets_development_item_id"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        op.f("ix_instruction_sheets_instruction_no"),
        table_name="instruction_sheets",
    )
    op.drop_index(
        "uq_instruction_sheets_development",
        table_name="instruction_sheets",
    )
    op.drop_table("instruction_sheets")

    # Drop enum types
    op.execute("DROP TYPE IF EXISTS review_action")
    op.execute("DROP TYPE IF EXISTS supplier_source")
    op.execute("DROP TYPE IF EXISTS material_category")
    op.execute("DROP TYPE IF EXISTS outsole_source_type")
    op.execute("DROP TYPE IF EXISTS version_origin")
    op.execute("DROP TYPE IF EXISTS instruction_status")
