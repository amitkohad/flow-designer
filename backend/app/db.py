"""Database engine and session helpers for the Flowforge BFF."""

from __future__ import annotations

import os
from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

DEFAULT_DATABASE_URL = "postgresql+psycopg://flowforge:flowforge@127.0.0.1:5432/flowforge"

Base = declarative_base()

engine: Engine
SessionLocal: sessionmaker[Session]


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def configure_engine(url: str | None = None) -> Engine:
    """(Re)bind the global engine — used by app startup and tests."""
    global engine, SessionLocal
    engine = create_engine(url or database_url(), pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return engine


configure_engine()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
