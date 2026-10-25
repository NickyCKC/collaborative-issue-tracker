"""Integration tests use real PostgreSQL and roll back each case."""
import pytest
from alembic import command
from alembic.config import Config
from tests.client import AppClient as TestClient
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
def db(engine):
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode='create_savepoint') as session:
            def request_session():
                try:
                    yield session
                except Exception:
                    # Production closes its request session on failure, rolling back.
                    session.rollback()
                    raise
            app.dependency_overrides[get_session] = request_session
            try:
                yield session
            finally:
                app.dependency_overrides.clear()
        transaction.rollback()


@pytest.fixture
def anonymous(db):
    with TestClient(app) as client:
        yield client


@pytest.fixture
def client(anonymous):
    result = anonymous.post('/api/auth/register', json={'username': 'test_owner', 'password': 'local-test-password'})
    assert result.status_code == 201
    anonymous.headers['X-CSRF-Token'] = result.json()['csrf_token']
    workspace = anonymous.post('/api/workspaces', json={'name': 'Test workspace'})
    assert workspace.status_code == 201
    anonymous.workspace_id = workspace.json()['id']
    return anonymous
