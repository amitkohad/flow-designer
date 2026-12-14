"""Test fixtures: migrate an isolated Postgres DB for critical-path tests."""

from __future__ import annotations

import os
import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

# Isolated DB so local `flowforge` data is not wiped by tests.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://flowforge:flowforge@127.0.0.1:5432/flowforge_test",
)


@pytest.fixture(scope="session")
def migrated_database() -> str:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    bootstrap = create_engine(TEST_DATABASE_URL)
    with bootstrap.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    bootstrap.dispose()

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(cfg, "head")

    from app.db import configure_engine

    configure_engine(TEST_DATABASE_URL)
    yield TEST_DATABASE_URL


@pytest.fixture()
def client(migrated_database: str) -> TestClient:
    from app.db import SessionLocal, configure_engine
    from app.main import app
    from app.models import (
        ApprovalDecision,
        AuditEvent,
        ConnectorInstance,
        Flow,
        FlowVersion,
        HumanTask,
        SecretRecord,
        WebhookTrigger,
    )

    configure_engine(migrated_database)

    with SessionLocal() as session:
        session.query(ApprovalDecision).delete()
        session.query(HumanTask).delete()
        session.query(ConnectorInstance).delete()
        session.query(SecretRecord).delete()
        session.query(WebhookTrigger).delete()
        session.query(AuditEvent).delete()
        session.query(FlowVersion).delete()
        session.query(Flow).delete()
        session.commit()

    # Existing critical-path tests assume a builder with full product roles.
    # Restricted-role cases set X-Flowforge-Roles explicitly per request.
    with TestClient(
        app,
        headers={
            "X-Flowforge-User": "test-builder",
            "X-Flowforge-Roles": "editor,publisher,operator,approver",
        },
    ) as test_client:
        yield test_client


@pytest.fixture()
def sample_graph() -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
            {"id": "n2", "type": "HTTP", "data": {"method": "GET", "url": "https://example.test"}},
        ],
        "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
        "meta": {"schema": "flowforge.graph.v0", "nonce": str(uuid.uuid4())},
    }
