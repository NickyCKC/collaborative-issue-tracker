"""Connection settings and a database session for each request."""
import json
import os
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]


def database_url(test: bool = False) -> str:
    name = 'TEST_DATABASE_URL' if test else 'DATABASE_URL'
    if configured := os.getenv(name):
        return configured
    path = ROOT / '.local' / 'database.json'
    if not path.exists():
        raise RuntimeError(f'Start npm run db first, or set {name}. See README.md.')
    settings = json.loads(path.read_text())
    return URL.create(
        'postgresql+psycopg', username=settings['user'], password=settings['password'],
        host='127.0.0.1', port=settings['port'],
        database='issue_tracker_test' if test else 'issue_tracker',
    ).render_as_string(hide_password=False)


@lru_cache
def get_engine():
    return create_engine(database_url(), pool_pre_ping=True)


def get_session():
    with Session(get_engine()) as session:
        yield session
