"""Small readiness signals without exposing account or workspace data."""
from datetime import datetime, timezone

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.auth import Database
from backend.database import ROOT
from backend.models import ServiceHeartbeat

router = APIRouter(prefix='/api', tags=['Health'])
config = Config(str(ROOT / 'alembic.ini'))
config.set_main_option('script_location', str(ROOT / 'migrations'))
SCHEMA_HEAD = ScriptDirectory.from_config(config).get_current_head()


def heartbeat(engine):
    now = datetime.now(timezone.utc)
    statement = insert(ServiceHeartbeat).values(name='notifications', last_seen=now)
    with Session(engine) as session, session.begin():
        session.execute(statement.on_conflict_do_update(index_elements=[ServiceHeartbeat.name], set_={'last_seen': now}))


@router.get('/live')
def live():
    return {'status': 'ok'}


@router.get('/ready')
def ready(session: Database):
    checks = dict(database=False, schema=False, worker=False)
    try:
        checks['database'] = session.scalar(text('SELECT 1')) == 1
        checks['schema'] = session.scalar(text('SELECT version_num FROM alembic_version')) == SCHEMA_HEAD
        last = session.scalar(select(ServiceHeartbeat.last_seen).where(ServiceHeartbeat.name == 'notifications'))
        checks['worker'] = last is not None and 0 <= (datetime.now(timezone.utc) - last).total_seconds() <= 60
    except SQLAlchemyError:
        session.rollback()
    healthy = all(checks.values())
    return JSONResponse({'status': 'ok' if healthy else 'unavailable', 'checks': checks}, status_code=200 if healthy else 503)
