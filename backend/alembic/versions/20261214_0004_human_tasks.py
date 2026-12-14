"""Add human_tasks + approval_decisions inbox/audit tables (D1 / T003).

Revision ID: 20261214_0004
Revises: 20261214_0003
Create Date: 2026-12-14

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261214_0004"
down_revision: Union[str, None] = "20261214_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "human_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=200), nullable=False),
        sa.Column("run_id", sa.String(length=200), nullable=True),
        sa.Column("flow_id", sa.String(length=64), nullable=False),
        sa.Column("flow_version", sa.String(length=32), nullable=False),
        sa.Column("node_id", sa.String(length=128), nullable=False),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column(
            "assignees",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "workflow_id",
            "node_id",
            name="uq_human_tasks_workflow_node",
        ),
    )
    op.create_index("ix_human_tasks_tenant_id", "human_tasks", ["tenant_id"])
    op.create_index("ix_human_tasks_status", "human_tasks", ["status"])
    op.create_index("ix_human_tasks_workflow_id", "human_tasks", ["workflow_id"])

    op.create_table(
        "approval_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("human_task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", sa.String(length=255), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("update_id", sa.String(length=200), nullable=True),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["human_task_id"],
            ["human_tasks.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "human_task_id",
            name="uq_approval_decisions_human_task",
        ),
    )
    op.create_index(
        "ix_approval_decisions_human_task_id",
        "approval_decisions",
        ["human_task_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_approval_decisions_human_task_id",
        table_name="approval_decisions",
    )
    op.drop_table("approval_decisions")
    op.drop_index("ix_human_tasks_workflow_id", table_name="human_tasks")
    op.drop_index("ix_human_tasks_status", table_name="human_tasks")
    op.drop_index("ix_human_tasks_tenant_id", table_name="human_tasks")
    op.drop_table("human_tasks")
