"""Integration tests use real PostgreSQL and roll back each case."""
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.database import ROOT, database_url, get_session
from backend.main import app


@pytest.fixture(scope='session')
def engine():
    url = database_url(test=True)
    if not (make_url(url).database or '').endswith('_test'):
        raise RuntimeError('Tests require a dedicated database whose name ends in _test.')
    config = Config(str(ROOT / 'alembic.ini'))
    config.set_main_option('script_location', str(ROOT / 'migrations'))
    config.set_main_option('sqlalchemy.url', url.replace('%', '%%'))
    command.upgrade(config, 'head')
    engine = create_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine):
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode='create_savepoint') as session:
            app.dependency_overrides[get_session] = lambda: session
            try:
                with TestClient(app) as client:
                    yield client
            finally:
                app.dependency_overrides.clear()
        transaction.rollback()
