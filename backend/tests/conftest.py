"""Shared pytest fixtures for SentinelOps backend tests."""

import pytest

from app.core.database import Base, engine
from app.models import db as _models  # noqa: F401


@pytest.fixture(autouse=True)
def reset_database() -> None:
    """Recreate all tables before each test for clean isolation."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
