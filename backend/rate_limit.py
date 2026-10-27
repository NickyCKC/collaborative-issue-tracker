"""Persist auth attempt limits independently of failed request transactions."""
import hashlib
import hmac
import ipaddress
import math
import os
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import case, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.database import get_rate_engine as get_engine
from backend.models import AuthAttempt
from backend.settings import settings

ENABLED = settings.production or os.getenv('AUTH_RATE_LIMIT_ENABLED', 'false').lower() == 'true'
LIMITS = {'login_ip': (30, 600), 'login_account': (10, 600), 'register_ip': (10, 3600),
          'recover_ip': (20, 600), 'recover_account': (5, 600), 'rotate_account': (5, 600)}


def identity_hash(identity):
    return hmac.new(settings.rate_secret.encode(), identity.encode(), hashlib.sha256).hexdigest()


def consume(engine, scope, identity, limit, seconds, now=None):
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=seconds)
    digest = identity_hash(identity)
    statement = insert(AuthAttempt).values(scope=scope, identity_hash=digest, started_at=now, attempts=1)
    statement = statement.on_conflict_do_update(index_elements=[AuthAttempt.scope, AuthAttempt.identity_hash], set_={
        'started_at': case((AuthAttempt.started_at <= cutoff, now), else_=AuthAttempt.started_at),
        'attempts': case((AuthAttempt.started_at <= cutoff, 1), else_=func.least(AuthAttempt.attempts + 1, limit + 1)),
    }).returning(AuthAttempt.attempts, AuthAttempt.started_at)
    with Session(engine) as session, session.begin():
        count, started = session.execute(statement).one()
    if count > limit:
        retry = max(1, math.ceil((started + timedelta(seconds=seconds) - now).total_seconds()))
        raise HTTPException(429, 'Too many attempts. Try again later.', headers={'Retry-After': str(retry)})


def client_identity(request):
    host = request.client.host if request.client else 'unknown'
    # Only trust forwarding from explicitly configured proxy networks. Walk the
    # chain from the nearest proxy, so a caller's forged leftmost IP is ignored.
    try:
        networks = [ipaddress.ip_network(value.strip()) for value in os.getenv('TRUSTED_PROXY_CIDRS', '').split(',') if value.strip()]
        chain = [item.strip() for item in request.headers.get('x-forwarded-for', '').split(',') if item.strip()] + [host]
        for value in reversed(chain):
            address = ipaddress.ip_address(value)
            if not any(address in network for network in networks):
                return str(address)
        return host
    except ValueError:
        return host


def limit_auth(request, action, username):
    if not ENABLED:
        return
    for scope, identity in [(action + '_ip', client_identity(request)), (action + '_account', username)]:
        if scope in LIMITS:
            consume(get_engine(), scope, identity, *LIMITS[scope])
