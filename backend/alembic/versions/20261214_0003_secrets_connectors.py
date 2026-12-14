"""Add secrets + connector_instances for G1 catalog / secret store.

Revision ID: 20261214_0003
Revises: 20261212_0002
Create Date: 2026-12-14

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261214_0003"
down_revision: Union[str, None] = "20261212_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "secrets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=False),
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
        sa.UniqueConstraint("tenant_id", "name", name="uq_secrets_tenant_name"),
    )
    op.create_index("ix_secrets_tenant_id", "secrets", ["tenant_id"])

    op.create_table(
        "connector_instances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=128), nullable=False),
        sa.Column("connector_type", sa.String(length=64), nullable=False),
        sa.Column(
            "auth_status",
            sa.String(length=32),
            server_default="not_configured",
            nullable=False,
        ),
        sa.Column("secret_ref", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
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
        sa.ForeignKeyConstraint(["secret_ref"], ["secrets.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "tenant_id",
            "connector_type",
            name="uq_connector_instances_tenant_type",
        ),
    )
    op.create_index(
        "ix_connector_instances_tenant_id", "connector_instances", ["tenant_id"]
    )


def downgrade() -> None:
    op.drop_index(
        "ix_connector_instances_tenant_id", table_name="connector_instances"
    )
    op.drop_table("connector_instances")
    op.drop_index("ix_secrets_tenant_id", table_name="secrets")
    op.drop_table("secrets")
