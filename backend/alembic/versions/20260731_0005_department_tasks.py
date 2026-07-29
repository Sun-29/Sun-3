"""Create task groups, department tasks, task dependencies, and progress events.

Revision ID: 20260731_0005
Revises: 20260730_0004
Create Date: 2026-07-31
"""

from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260731_0005"
down_revision = "20260730_0004"
branch_labels = None
depends_on = None


def upgrade():
    # task_groups
    op.create_table("task_groups",
        sa.Column("instruction_sheet_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instruction_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("development_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("material_demand_batch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("revision_warning", sa.Boolean(), nullable=False),
        sa.Column("generated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cancel_reason", sa.String(500), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["activated_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["cancelled_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["development_item_id"], ["development_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["generated_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["instruction_sheet_id"], ["instruction_sheets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["instruction_version_id"], ["instruction_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["material_demand_batch_id"], ["material_demand_batches.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("instruction_version_id"),
    )
    op.create_index("ix_task_groups_sheet", "task_groups", ["instruction_sheet_id"], unique=False)
    op.create_index("ix_task_groups_status", "task_groups", ["status"], unique=False)

    # department_tasks
    op.create_table("department_tasks",
        sa.Column("task_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department", sa.String(20), nullable=False),
        sa.Column("task_name", sa.String(200), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("assigned_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("planned_quantity", sa.Integer(), nullable=False),
        sa.Column("completed_quantity", sa.Integer(), nullable=False),
        sa.Column("material_readiness_status", sa.String(20), nullable=False),
        sa.Column("material_readiness_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("planned_start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("planned_finish_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_finish_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pause_reason", sa.String(500), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assigned_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_group_id"], ["task_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_group_id", "department"),
    )
    op.create_index("ix_dept_tasks_group", "department_tasks", ["task_group_id"], unique=False)
    op.create_index("ix_dept_tasks_dept", "department_tasks", ["department"], unique=False)
    op.create_index("ix_dept_tasks_status", "department_tasks", ["status"], unique=False)

    # task_dependencies
    op.create_table("task_dependencies",
        sa.Column("predecessor_task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("successor_task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dependency_type", sa.String(20), nullable=False),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["predecessor_task_id"], ["department_tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["successor_task_id"], ["department_tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_task_deps_pred", "task_dependencies", ["predecessor_task_id"], unique=False)
    op.create_index("ix_task_deps_succ", "task_dependencies", ["successor_task_id"], unique=False)

    # task_progress_events
    op.create_table("task_progress_events",
        sa.Column("department_task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(30), nullable=False),
        sa.Column("from_status", sa.String(20), nullable=True),
        sa.Column("to_status", sa.String(20), nullable=True),
        sa.Column("previous_completed_quantity", sa.Integer(), nullable=False),
        sa.Column("new_completed_quantity", sa.Integer(), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["department_task_id"], ["department_tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_progress_events_task", "task_progress_events", ["department_task_id"], unique=False)
    op.create_index("ix_progress_events_created", "task_progress_events", ["created_at"], unique=False)


def downgrade():
    op.drop_index("ix_progress_events_created", table_name="task_progress_events")
    op.drop_index("ix_progress_events_task", table_name="task_progress_events")
    op.drop_table("task_progress_events")
    op.drop_index("ix_task_deps_succ", table_name="task_dependencies")
    op.drop_index("ix_task_deps_pred", table_name="task_dependencies")
    op.drop_table("task_dependencies")
    op.drop_index("ix_dept_tasks_status", table_name="department_tasks")
    op.drop_index("ix_dept_tasks_dept", table_name="department_tasks")
    op.drop_index("ix_dept_tasks_group", table_name="department_tasks")
    op.drop_table("department_tasks")
    op.drop_index("ix_task_groups_status", table_name="task_groups")
    op.drop_index("ix_task_groups_sheet", table_name="task_groups")
    op.drop_table("task_groups")
