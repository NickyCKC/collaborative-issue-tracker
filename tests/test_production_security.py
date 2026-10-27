import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend import auth, rate_limit
from backend.database import ROOT, database_url
from backend.models import AuthAttempt, LoginSession, ServiceHeartbeat, User
from backend.schemas import RecoveryInput
from backend.settings import load_settings
from tests.client import AppClient
from tests.test_accounts import PASSWORD, register
from backend.main import app


def test_recovery_code_is_hashed_rotates_and_revokes_all_old_sessions(anonymous, db):
    first = register(anonymous)
    code = first.json()['recovery_code']
    user = db.scalar(select(User).where(User.username == 'account_one'))
    assert len(code) == 43 and user.recovery_hash == auth.token_hash(code)
    assert code != user.recovery_hash
    assert 'recovery_code' not in anonymous.get('/api/auth/me').json()
    with AppClient(app) as recovering:
        result = recovering.post('/api/auth/recover', json={'username': 'ACCOUNT_ONE', 'recovery_code': code, 'password': 'new-test-password'})
        assert result.status_code == 200
        assert result.json()['recovery_code'] != code
        assert anonymous.get('/api/auth/me').status_code == 401
        assert recovering.post('/api/auth/recover', json={'username': 'account_one', 'recovery_code': code, 'password': PASSWORD}).status_code == 401
        assert recovering.post('/api/auth/login', json={'username': 'account_one', 'password': PASSWORD}).status_code == 401
        assert recovering.post('/api/auth/login', json={'username': 'account_one', 'password': 'new-test-password'}).status_code == 200


def test_old_accounts_can_generate_code_with_password_and_csrf(anonymous, db):
    first = register(anonymous)
    user = db.scalar(select(User).where(User.username == 'account_one'))
    user.recovery_hash = None; db.commit()
    assert anonymous.post('/api/auth/recovery-code', json={'password': 'wrong-password'}).status_code == 403
    assert anonymous.get('/api/auth/me').status_code == 200
    token = anonymous.headers.pop('X-CSRF-Token')
    assert anonymous.post('/api/auth/recovery-code', json={'password': PASSWORD}).status_code == 403
    anonymous.headers['X-CSRF-Token'] = token
    result = anonymous.post('/api/auth/recovery-code', json={'password': PASSWORD})
    assert result.status_code == 200
    assert user.recovery_hash == auth.token_hash(result.json()['recovery_code'])
    assert result.json()['recovery_code'] != first.json()['recovery_code']
    known = anonymous.post('/api/auth/recover', json={'username': 'account_one', 'recovery_code': 'x'*43, 'password': PASSWORD})
    unknown = anonymous.post('/api/auth/recover', json={'username': 'unknown_account', 'recovery_code': 'x'*43, 'password': PASSWORD})
    assert known.status_code == unknown.status_code == 401 and known.json() == unknown.json()


def test_simultaneous_recovery_has_one_winner(engine):
    username = 'recover_' + uuid4().hex[:20]
    code = 'a'*43
    with Session(engine) as session, session.begin():
        user = User(username=username, password_hash=auth.passwords.hash(PASSWORD), recovery_hash=auth.token_hash(code))
        session.add(user); session.flush(); uid = user.id
    def recover(_):
        with Session(engine) as session:
            try:
                auth.recover(RecoveryInput(username=username, password='replacement-password', recovery_code=code),
                    SimpleNamespace(cookies={}, headers={}, client=None), Response(), session)
                return 200
            except HTTPException as error:
                session.rollback(); return error.status_code
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(recover, [1, 2])) == [200, 401]
        with Session(engine) as session:
            assert session.scalar(select(func.count()).select_from(LoginSession).where(LoginSession.user_id == uid)) == 1
    finally:
        with Session(engine) as session, session.begin():
            session.execute(delete(User).where(User.id == uid))


def test_rate_limit_is_atomic_persistent_and_resets(engine):
    identity, scope = uuid4().hex, 'concurrency_test'
    now = datetime.now(timezone.utc)
    def attempt(_):
        try:
            rate_limit.consume(engine, scope, identity, 3, 600, now)
            return 200
        except HTTPException as error:
            assert int(error.headers['Retry-After']) > 0
            return error.status_code
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(attempt, range(8)))
        assert results.count(200) == 3 and results.count(429) == 5
        with Session(engine) as session:
            assert session.get(AuthAttempt, (scope, rate_limit.identity_hash(identity))).attempts == 4
        rate_limit.consume(engine, scope, identity, 3, 600, now + timedelta(seconds=601))
    finally:
        with Session(engine) as session, session.begin():
            session.execute(delete(AuthAttempt).where(AuthAttempt.scope == scope, AuthAttempt.identity_hash == rate_limit.identity_hash(identity)))


def test_failed_logins_share_limits_across_clients(anonymous, engine, monkeypatch):
    identity = uuid4().hex
    monkeypatch.setattr(rate_limit, 'ENABLED', True)
    monkeypatch.setattr(rate_limit, 'get_engine', lambda: engine)
    monkeypatch.setattr(rate_limit, 'client_identity', lambda request: identity)
    monkeypatch.setattr(rate_limit, 'LIMITS', {'login_ip': (2, 600)})
    try:
        for _ in range(2):
            assert anonymous.post('/api/auth/login', json={'username': 'unknown_user', 'password': PASSWORD}).status_code == 401
        with AppClient(app) as another:
            result = another.post('/api/auth/login', json={'username': 'different_user', 'password': PASSWORD})
            assert result.status_code == 429 and 'retry-after' in result.headers
    finally:
        with Session(engine) as session, session.begin():
            session.execute(delete(AuthAttempt).where(AuthAttempt.scope == 'login_ip', AuthAttempt.identity_hash == rate_limit.identity_hash(identity)))


def test_forwarding_is_only_trusted_from_explicit_networks(monkeypatch):
    monkeypatch.setenv('TRUSTED_PROXY_CIDRS', '10.0.0.0/8')
    request = SimpleNamespace(client=SimpleNamespace(host='203.0.113.8'), headers={'x-forwarded-for': '198.51.100.10'})
    assert rate_limit.client_identity(request) == '203.0.113.8'
    request.client.host = '10.0.0.2'
    request.headers['x-forwarded-for'] = '1.2.3.4, 198.51.100.10'
    assert rate_limit.client_identity(request) == '198.51.100.10'


def test_streamed_request_body_limit_and_request_ids(anonymous):
    result = anonymous.post('/api/auth/login', content=iter([b'x'*10000]*4), headers={'Content-Type': 'application/json', 'X-Request-ID': 'untrusted'})
    assert result.status_code == 413
    assert result.headers['cache-control'] == 'no-store'
    assert len(result.headers['x-request-id']) == 32 and result.headers['x-request-id'] != 'untrusted'


def test_readiness_checks_schema_and_worker_age(anonymous, db):
    assert anonymous.get('/api/live').json() == {'status': 'ok'}
    result = anonymous.get('/api/ready')
    assert result.status_code == 503 and result.json()['checks']['database']
    record = ServiceHeartbeat(name='notifications', last_seen=datetime.now(timezone.utc)-timedelta(seconds=90))
    db.add(record); db.commit()
    assert anonymous.get('/api/ready').status_code == 503
    record.last_seen = datetime.now(timezone.utc); db.commit()
    assert anonymous.get('/api/ready').status_code == 200


@pytest.mark.parametrize('missing', ['PUBLIC_ORIGIN', 'AUTH_RATE_SECRET', 'DATABASE_URL'])
def test_production_configuration_fails_closed(monkeypatch, missing):
    for key in ['RENDER_EXTERNAL_URL', 'COOKIE_SECURE', 'APP_ROLE']:
        monkeypatch.delenv(key, raising=False)
    for key, value in {'APP_ENV': 'production', 'PUBLIC_ORIGIN': 'https://tracker.example', 'AUTH_RATE_SECRET': 'x'*32, 'DATABASE_URL': 'postgresql://unused'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv(missing)
    with pytest.raises(RuntimeError):
        load_settings()


def test_production_headers_and_hosts_in_fresh_process(engine):
    env = dict(os.environ, APP_ENV='production', APP_ROLE='web', PUBLIC_ORIGIN='https://tracker.example',
        AUTH_RATE_SECRET='test-only-secret-'*3, COOKIE_SECURE='true', DATABASE_URL=database_url(test=True))
    code = '''
from fastapi.testclient import TestClient
from backend.main import app
assert app.docs_url is None and app.openapi_url is None
with TestClient(app, base_url='https://tracker.example') as client:
    result=client.get('/api/live')
    assert result.status_code==200
    assert "default-src 'self'" in result.headers['content-security-policy']
    assert result.headers['strict-transport-security']=='max-age=31536000'
    assert client.post('/api/auth/login', headers={'Origin':'https://attacker.example'}, json={}).status_code==403
    assert client.get('/api/live', headers={'Host':'attacker.example'}).status_code==400
'''
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env, capture_output=True, timeout=25)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
