"""Общие фикстуры. Тесты с БД используют TEST_DATABASE_URL и пропускаются без него."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

DATA = Path(__file__).parent / "data"
ROOT = Path(__file__).parent.parent


@pytest.fixture
def csv_v1() -> bytes:
    return (DATA / "catalog_v1.csv").read_bytes()


@pytest.fixture
def csv_v2() -> bytes:
    return (DATA / "catalog_v2.csv").read_bytes()


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL не задан — тесты с PostgreSQL пропущены")
    return url


@pytest.fixture(scope="session")
def engine(db_url: str) -> Iterator[Engine]:
    """Схема создаётся настоящими миграциями — так тесты заодно проверяют Alembic."""
    from alembic import command
    from alembic.config import Config

    from metacheck.config import get_settings
    from metacheck.infra.db import make_engine

    os.environ["DATABASE_URL"] = db_url
    get_settings.cache_clear()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    eng = make_engine(db_url)
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> Iterator[sessionmaker[Session]]:
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE issues, check_runs, dataset_versions, datasets CASCADE"))
    from metacheck.infra.db import make_session_factory

    yield make_session_factory(engine)
