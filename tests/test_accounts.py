from datetime import datetime, timedelta, timezone

import pytest
from tests.client import AppClient as TestClient
from sqlalchemy import select

from backend import auth
from backend.main import app
from backend.models import LoginSession, User
from scripts.reset_local_password import reset_password

PASSWORD = 'local-test-password'


def register(client, username='account_one'):
    response = client.post('/api/auth/register', json={'username': username, 'password': PASSWORD})
    assert response.status_code == 201
    client.headers['X-CSRF-Token'] = response.json()['csrf_token']
    return response


def test_passwords_and_session_secrets_are_not_returned_or_stored_raw(anonymous, db):
    response = register(anonymous)
    assert set(response.json()) == {'user', 'csrf_token', 'expires_at', 'recovery_code'}
    assert set(response.json()['user']) == {'id', 'username'}
    user = db.scalar(select(User).where(User.username == 'account_one'))
    assert user.password_hash.startswith('$argon2id$')
    assert user.password_hash != PASSWORD
    raw_token = anonymous.cookies.get(auth.COOKIE)
    stored = db.get(LoginSession, auth.token_hash(raw_token))
    assert stored is not None and stored.token_hash != raw_token
    assert db.get(LoginSession, raw_token) is None
    cookie = response.headers['set-cookie'].lower()
    assert 'httponly' in cookie and 'samesite=strict' in cookie and 'path=/api' in cookie
    assert 'max-age=28800' in cookie
    me = anonymous.get('/api/auth/me')
    assert me.json()['user']['id'] == user.id
    assert me.headers['cache-control'] == 'no-store'


def test_registration_normalizes_username_and_duplicate_is_rejected(anonymous):
    response = register(anonymous, '  Account_One  ')
    assert response.json()['user']['username'] == 'account_one'
    duplicate = anonymous.post('/api/auth/register', json={'username': 'ACCOUNT_ONE', 'password': PASSWORD})
    assert duplicate.status_code == 409


@pytest.mark.parametrize('body', [
    {'username': 'ab', 'password': PASSWORD}, {'username': 'x' * 33, 'password': PASSWORD},
    {'username': 'invalid name', 'password': PASSWORD}, {'username': 'valid_user', 'password': 'short'},
    {'username': 'valid_user', 'password': 'x' * 129}, {'username': 'valid_user', 'password': PASSWORD, 'role': 'owner'},
])
def test_invalid_credentials_and_privilege_fields_rejected_without_echo(anonymous, body):
    response = anonymous.post('/api/auth/register', json=body)
    assert response.status_code == 422
    assert all(set(item) == {'loc', 'msg', 'type'} for item in response.json()['detail'])
    assert all(value != body['password'] for item in response.json()['detail'] for value in item.values())


def test_wrong_password_and_unknown_username_have_same_error(anonymous):
    register(anonymous)
    wrong = anonymous.post('/api/auth/login', json={'username': 'account_one', 'password': 'incorrect-password'})
    missing = anonymous.post('/api/auth/login', json={'username': 'unknown_user', 'password': 'incorrect-password'})
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json()


def test_login_rotates_existing_session_and_old_cookie_is_rejected(anonymous):
    register(anonymous)
    old_cookie = anonymous.cookies.get(auth.COOKIE)
    response = anonymous.post('/api/auth/login', json={'username': 'account_one', 'password': PASSWORD})
    assert response.status_code == 200
    assert anonymous.cookies.get(auth.COOKIE) != old_cookie
    with TestClient(app) as replay:
        replay.cookies.set(auth.COOKIE, old_cookie, path='/api')
        assert replay.get('/api/auth/me').status_code == 401


def test_logout_invalidates_the_cookie_even_if_replayed(anonymous):
    register(anonymous)
    old_cookie = anonymous.cookies.get(auth.COOKIE)
    response = anonymous.post('/api/auth/logout')
    assert response.status_code == 204
    assert anonymous.get('/api/auth/me').status_code == 401
    anonymous.cookies.set(auth.COOKIE, old_cookie, path='/api')
    assert anonymous.get('/api/workspaces').status_code == 401


def test_expired_session_cannot_read_or_write(anonymous, db):
    register(anonymous)
    login = db.get(LoginSession, auth.token_hash(anonymous.cookies.get(auth.COOKIE)))
    login.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    assert anonymous.get('/api/workspaces').status_code == 401
    assert anonymous.post('/api/workspaces', json={'name': 'Denied'}).status_code == 401


@pytest.mark.parametrize('cookie', ['', 'invented', 'x' * 43])
def test_invalid_or_missing_session_rejected(anonymous, cookie):
    anonymous.cookies.set(auth.COOKIE, cookie, path='/api')
    assert anonymous.get('/api/auth/me').status_code == 401


@pytest.mark.parametrize('method,path,body', [
    ('GET', '/api/workspaces', None), ('POST', '/api/workspaces', {'name': 'Denied'}),
    ('GET', '/api/workspaces/1', None), ('PUT', '/api/workspaces/1', {'name': 'Denied'}),
    ('GET', '/api/workspaces/1/members', None), ('GET', '/api/workspaces/1/projects', None),
    ('POST', '/api/workspaces/1/projects', {'name': 'Denied'}),
    ('GET', '/api/projects/1', None), ('PUT', '/api/projects/1', {'name': 'Denied'}),
    ('DELETE', '/api/projects/1', None), ('GET', '/api/projects/1/issues', None),
    ('POST', '/api/projects/1/issues', {'title': 'Denied'}),
    ('GET', '/api/projects/1/issues/1', None), ('PUT', '/api/projects/1/issues/1', {'title': 'Denied'}),
    ('DELETE', '/api/projects/1/issues/1', None), ('POST', '/api/auth/logout', None),
])
def test_every_application_route_requires_authentication(anonymous, method, path, body):
    assert anonymous.request(method, path, json=body).status_code == 401


def test_csrf_missing_wrong_and_another_sessions_token_rejected(anonymous):
    register(anonymous)
    valid = anonymous.headers.pop('X-CSRF-Token')
    assert anonymous.post('/api/workspaces', json={'name': 'Denied'}).status_code == 403
    anonymous.headers['X-CSRF-Token'] = 'wrong'
    assert anonymous.post('/api/auth/logout').status_code == 403
    with TestClient(app) as other:
        response = register(other, 'account_two')
        anonymous.headers['X-CSRF-Token'] = response.json()['csrf_token']
        assert anonymous.post('/api/workspaces', json={'name': 'Denied'}).status_code == 403
    anonymous.headers['X-CSRF-Token'] = valid
    assert anonymous.post('/api/workspaces', json={'name': 'Allowed'}).status_code == 201


@pytest.mark.parametrize('path', ['/api/auth/login', '/api/auth/register', '/api/workspaces', '/api/auth/logout'])
def test_cross_origin_browser_writes_rejected(anonymous, path):
    register(anonymous)
    response = anonymous.post(path, json={'username': 'account_one', 'password': PASSWORD}, headers={'Origin': 'https://untrusted.example'})
    assert response.status_code == 403


def test_allowed_development_origin_and_secure_cookie_configuration(anonymous, monkeypatch):
    monkeypatch.setattr(auth, 'COOKIE_SECURE', True)
    response = anonymous.post('/api/auth/register', json={'username': 'account_one', 'password': PASSWORD}, headers={'Origin': 'http://127.0.0.1:5173'})
    assert response.status_code == 201
    assert 'secure' in response.headers['set-cookie'].lower()


def test_operator_password_reset_revokes_all_sessions(anonymous, db):
    register(anonymous)
    with TestClient(app) as other:
        assert other.post('/api/auth/login', json={'username': 'account_one', 'password': PASSWORD}).status_code == 200
        reset_password(db, 'account_one', 'new-local-password')
        assert anonymous.get('/api/auth/me').status_code == 401
        assert other.get('/api/auth/me').status_code == 401
        assert other.post('/api/auth/login', json={'username': 'account_one', 'password': PASSWORD}).status_code == 401
        assert other.post('/api/auth/login', json={'username': 'account_one', 'password': 'new-local-password'}).status_code == 200
