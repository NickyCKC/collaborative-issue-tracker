"""Opaque cookie sessions; only token hashes are stored in PostgreSQL."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_session
from backend.models import LoginSession, User
from backend.schemas import AuthRead, Credentials, UserRead

router = APIRouter(prefix='/api/auth', tags=['Accounts'])
Database = Annotated[Session, Depends(get_session)]
COOKIE = 'issue_tracker_session'
SESSION_SECONDS = 8 * 60 * 60
COOKIE_SECURE = os.getenv('COOKIE_SECURE', 'false').lower() == 'true'
passwords = PasswordHasher()
# Unknown usernames still perform an Argon2 verification, avoiding a quick exit.
DUMMY_HASH = passwords.hash(secrets.token_urlsafe(32))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_login(request: Request, session: Database, csrf_header: Annotated[str | None, Header(alias='X-CSRF-Token')] = None) -> LoginSession:
    token = request.cookies.get(COOKIE, '')
    login = session.get(LoginSession, token_hash(token)) if len(token) == 43 else None
    if login is None or login.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(401, 'Sign in to continue.')
    if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
        if not hmac.compare_digest(login.csrf_token.encode(), (csrf_header or '').encode()):
            raise HTTPException(403, 'Refresh the page and try again.')
    return login


Authenticated = Annotated[LoginSession, Depends(require_login)]


def auth_response(user: User, login: LoginSession) -> AuthRead:
    return AuthRead(user=UserRead.model_validate(user), csrf_token=login.csrf_token, expires_at=login.expires_at)


def start_session(user: User, request: Request, response: Response, session: Session) -> AuthRead:
    previous = request.cookies.get(COOKIE)
    if previous:
        session.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(previous)))
    # Expired sessions are rejected even before this cleanup occurs.
    session.execute(delete(LoginSession).where(LoginSession.expires_at <= datetime.now(timezone.utc)))
    token = secrets.token_urlsafe(32)
    login = LoginSession(token_hash=token_hash(token), user_id=user.id,
                         csrf_token=secrets.token_urlsafe(32),
                         expires_at=datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS))
    session.add(login)
    session.commit()
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=COOKIE_SECURE, samesite='strict', path='/api')
    return auth_response(user, login)


@router.post('/register', response_model=AuthRead, status_code=201)
def register(body: Credentials, request: Request, response: Response, session: Database):
    user = User(username=body.username, password_hash=passwords.hash(body.password))
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, 'Username is unavailable.') from None
    # Registration and its initial session are one transaction.
    return start_session(user, request, response, session)


@router.post('/login', response_model=AuthRead)
def login(body: Credentials, request: Request, response: Response, session: Database):
    user = session.scalar(select(User).where(User.username == body.username))
    try:
        passwords.verify(user.password_hash if user else DUMMY_HASH, body.password)
    except VerificationError:
        raise HTTPException(401, 'Incorrect username or password.') from None
    if user is None:
        raise HTTPException(401, 'Incorrect username or password.')
    if passwords.check_needs_rehash(user.password_hash):
        user.password_hash = passwords.hash(body.password)
    return start_session(user, request, response, session)


@router.get('/me', response_model=AuthRead)
def me(auth: Authenticated, session: Database):
    return auth_response(session.get(User, auth.user_id), auth)


@router.post('/logout', status_code=204)
def logout(auth: Authenticated, response: Response, session: Database):
    session.delete(auth)
    session.commit()
    response.delete_cookie(COOKIE, path='/api', secure=COOKIE_SECURE, httponly=True, samesite='strict')
    response.status_code = 204
    return response
