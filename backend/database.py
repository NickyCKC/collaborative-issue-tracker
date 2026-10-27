"""Connection settings and a database session for each request."""
import json
import os
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]


def database_url(test: bool = False) -> str:
    name = 'TEST_DATABASE_URL' if test else 'DATABASE_URL'
    if configured := os.getenv(name):
        parsed = make_url(configured.replace('postgres://', 'postgresql://', 1))
        if parsed.drivername == 'postgresql':
            parsed = parsed.set(drivername='postgresql+psycopg')
        if parsed.drivername != 'postgresql+psycopg':
            raise RuntimeError('Database connections require PostgreSQL with psycopg.')
        return parsed.render_as_string(hide_password=False)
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
    return create_engine(database_url(), pool_pre_ping=True, pool_size=3, max_overflow=2,
                         connect_args={'connect_timeout': 5, 'prepare_threshold': None})


@lru_cache
def get_rate_engine():
    # Rate-limit writes commit independently. A separate, small pool prevents
    # authenticated requests from holding every connection while awaiting one.
    return create_engine(database_url(), pool_pre_ping=True, pool_size=2, max_overflow=2,
                         connect_args={'connect_timeout': 5, 'prepare_threshold': None})


def get_session():
    with Session(get_engine()) as session:
        yield session
