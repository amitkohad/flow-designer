"""Add webhook_triggers table for B3 inbound triggers.

Revision ID: 20261212_0002
Revises: 20261212_0001
Create Date: 2026-12-12

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261212_0002"
down_revision: Union[str, None] = "20261212_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "webhook_triggers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("flow_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("flow_version", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column(
            "enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["flow_id"], ["flows.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("flow_id", name="uq_webhook_triggers_flow_id"),
        sa.UniqueConstraint("token", name="uq_webhook_triggers_token"),
    )
    op.create_index("ix_webhook_triggers_flow_id", "webhook_triggers", ["flow_id"])


def downgrade() -> None:
    op.drop_index("ix_webhook_triggers_flow_id", table_name="webhook_triggers")
    op.drop_table("webhook_triggers")
