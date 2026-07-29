"""Create suppliers, materials, demand batches, demands, orders, order items, arrivals, arrival batches, outsole cases, molds, and outsole arrivals.

Revision ID: 20260730_0004
Revises: 20260729_0003
Create Date: 2026-07-30
"""

from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260730_0004"
down_revision = "20260729_0003"
branch_labels = None
depends_on = None

supplier_type_enum = sa.Enum("MATERIAL", "OUTSOLE", "BOTH", "OTHER", name="supplier_type", native_enum=False, create_constraint=True)


def upgrade():
    # suppliers
    op.create_table("suppliers",
        sa.Column("supplier_code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("supplier_type", supplier_type_enum, nullable=False),
        sa.Column("contact_name", sa.String(100), nullable=True),
        sa.Column("contact_phone", sa.String(50), nullable=True),
        sa.Column("contact_email", sa.String(200), nullable=True),
        sa.Column("address", sa.String(500), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_suppliers_code", "suppliers", ["supplier_code"], unique=True)

    # materials
    op.create_table("materials",
        sa.Column("material_code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("material_category", sa.Enum("UPPER","LINING","INSOLE","OUTSOLE","HEEL","HARDWARE","ACCESSORY","PACKAGING","OTHER", name="material_category", native_enum=False, create_constraint=True), nullable=False),
        sa.Column("default_unit", sa.String(20), nullable=True),
        sa.Column("default_supplier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("specification", sa.String(500), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["default_supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_materials_code", "materials", ["material_code"], unique=True)
    op.create_index("ix_materials_category", "materials", ["material_category"], unique=False)

    # material_demand_batches
    op.create_table("material_demand_batches",
        sa.Column("instruction_sheet_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instruction_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("generated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_by_batch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["generated_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["instruction_sheet_id"], ["instruction_sheets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["instruction_version_id"], ["instruction_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["superseded_by_batch_id"], ["material_demand_batches.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("instruction_version_id"),
    )
    op.create_index("ix_demand_batches_sheet", "material_demand_batches", ["instruction_sheet_id"], unique=False)

    # material_demands
    op.create_table("material_demands",
        sa.Column("demand_batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_requirement_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("material_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("material_category", sa.Enum("UPPER","LINING","INSOLE","OUTSOLE","HEEL","HARDWARE","ACCESSORY","PACKAGING","OTHER", name="material_category", native_enum=False, create_constraint=True, create_type=False), nullable=False),
        sa.Column("material_name_snapshot", sa.String(200), nullable=False),
        sa.Column("color_snapshot", sa.String(100), nullable=True),
        sa.Column("specification_snapshot", sa.String(500), nullable=True),
        sa.Column("supplier_source", sa.Enum("CUSTOMER_SUPPLIED","CUSTOMER_NOMINATED","SELF_PURCHASE","UNDECIDED", name="supplier_source", native_enum=False, create_constraint=True, create_type=False), nullable=False),
        sa.Column("nominated_supplier_name", sa.String(200), nullable=True),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("unit", sa.String(20), nullable=True),
        sa.Column("required_quantity", sa.Numeric(14,4), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["demand_batch_id"], ["material_demand_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_requirement_id"], ["instruction_material_requirements.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_demands_batch", "material_demands", ["demand_batch_id"], unique=False)
    op.create_index("ix_demands_status", "material_demands", ["status"], unique=False)

    # material_orders
    op.create_table("material_orders",
        sa.Column("order_no", sa.String(50), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("expected_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("placed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_orders_no", "material_orders", ["order_no"], unique=True)
    op.create_index("ix_orders_supplier", "material_orders", ["supplier_id"], unique=False)
    op.create_index("ix_orders_status", "material_orders", ["status"], unique=False)

    # material_order_items
    op.create_table("material_order_items",
        sa.Column("material_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("material_demand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ordered_quantity", sa.Numeric(14,4), nullable=False),
        sa.Column("unit", sa.String(20), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["material_demand_id"], ["material_demands.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["material_order_id"], ["material_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_order_items_order", "material_order_items", ["material_order_id"], unique=False)
    op.create_index("ix_order_items_demand", "material_order_items", ["material_demand_id"], unique=False)

    # material_arrivals
    op.create_table("material_arrivals",
        sa.Column("arrival_no", sa.String(50), nullable=False),
        sa.Column("material_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("arrival_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("received_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("void_reason", sa.String(500), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["material_order_id"], ["material_orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["received_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["voided_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_arrivals_no", "material_arrivals", ["arrival_no"], unique=True)
    op.create_index("ix_arrivals_order", "material_arrivals", ["material_order_id"], unique=False)
    op.create_index("ix_arrivals_supplier", "material_arrivals", ["supplier_id"], unique=False)

    # material_arrival_batches
    op.create_table("material_arrival_batches",
        sa.Column("material_arrival_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("material_demand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("material_order_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("batch_no", sa.String(50), nullable=True),
        sa.Column("color", sa.String(100), nullable=True),
        sa.Column("specification", sa.String(500), nullable=True),
        sa.Column("quantity", sa.Numeric(14,4), nullable=False),
        sa.Column("unit", sa.String(20), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["material_arrival_id"], ["material_arrivals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["material_demand_id"], ["material_demands.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["material_order_item_id"], ["material_order_items.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_arrival_batches_arrival", "material_arrival_batches", ["material_arrival_id"], unique=False)
    op.create_index("ix_arrival_batches_demand", "material_arrival_batches", ["material_demand_id"], unique=False)

    # outsole_cases
    op.create_table("outsole_cases",
        sa.Column("instruction_sheet_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instruction_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("demand_batch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("supplier_name_snapshot", sa.String(200), nullable=True),
        sa.Column("required_quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["demand_batch_id"], ["material_demand_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["instruction_sheet_id"], ["instruction_sheets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["instruction_version_id"], ["instruction_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("instruction_version_id"),
    )
    op.create_index("ix_outsole_cases_sheet", "outsole_cases", ["instruction_sheet_id"], unique=False)
    op.create_index("ix_outsole_cases_status", "outsole_cases", ["status"], unique=False)

    # outsole_molds
    op.create_table("outsole_molds",
        sa.Column("outsole_case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mold_no", sa.String(100), nullable=True),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["outsole_case_id"], ["outsole_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_molds_case", "outsole_molds", ["outsole_case_id"], unique=False)

    # outsole_arrivals
    op.create_table("outsole_arrivals",
        sa.Column("outsole_case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_no", sa.String(50), nullable=True),
        sa.Column("size_label", sa.String(20), nullable=True),
        sa.Column("color", sa.String(100), nullable=True),
        sa.Column("quantity", sa.Numeric(14,4), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("received_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("void_reason", sa.String(500), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["outsole_case_id"], ["outsole_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["received_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["voided_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_outsole_arrivals_case", "outsole_arrivals", ["outsole_case_id"], unique=False)


def downgrade():
    op.drop_index("ix_outsole_arrivals_case", table_name="outsole_arrivals")
    op.drop_table("outsole_arrivals")
    op.drop_index("ix_molds_case", table_name="outsole_molds")
    op.drop_table("outsole_molds")
    op.drop_index("ix_outsole_cases_status", table_name="outsole_cases")
    op.drop_index("ix_outsole_cases_sheet", table_name="outsole_cases")
    op.drop_table("outsole_cases")
    op.drop_index("ix_arrival_batches_demand", table_name="material_arrival_batches")
    op.drop_index("ix_arrival_batches_arrival", table_name="material_arrival_batches")
    op.drop_table("material_arrival_batches")
    op.drop_index("ix_arrivals_supplier", table_name="material_arrivals")
    op.drop_index("ix_arrivals_order", table_name="material_arrivals")
    op.drop_index("ix_arrivals_no", table_name="material_arrivals")
    op.drop_table("material_arrivals")
    op.drop_index("ix_order_items_demand", table_name="material_order_items")
    op.drop_index("ix_order_items_order", table_name="material_order_items")
    op.drop_table("material_order_items")
    op.drop_index("ix_orders_status", table_name="material_orders")
    op.drop_index("ix_orders_supplier", table_name="material_orders")
    op.drop_index("ix_orders_no", table_name="material_orders")
    op.drop_table("material_orders")
    op.drop_index("ix_demands_status", table_name="material_demands")
    op.drop_index("ix_demands_batch", table_name="material_demands")
    op.drop_table("material_demands")
    op.drop_index("ix_demand_batches_sheet", table_name="material_demand_batches")
    op.drop_table("material_demand_batches")
    op.drop_index("ix_materials_category", table_name="materials")
    op.drop_index("ix_materials_code", table_name="materials")
    op.drop_table("materials")
    op.drop_index("ix_suppliers_code", table_name="suppliers")
    op.drop_table("suppliers")
    op.execute("DROP TYPE IF EXISTS supplier_type")
