"""Explicit edit preconditions and bounded duplicate protection for creates."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Header, HTTPException
from sqlalchemy import select

from backend.models import CreationRequest, User

IfMatch = Annotated[str | None, Header(alias='If-Match')]
IdempotencyKey = Annotated[str | None, Header(alias='Idempotency-Key')]


def check_version(header, item):
    if header is None:
        raise HTTPException(428, 'If-Match is required. Open the latest record before editing or deleting.')
    if not re.fullmatch(r'"[1-9][0-9]{0,9}"', header) or int(header[1:-1]) > 2147483647:
        raise HTTPException(422, 'If-Match must be a quoted positive version, such as "1".')
    if int(header[1:-1]) != item.version:
        raise HTTPException(412, 'This record changed since you opened it. Reload the latest record before trying again.')


def start_creation(session, user_id, key, scope, body):
    if key is None or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}', key):
        raise HTTPException(400, 'Supply an Idempotency-Key containing 16-80 letters, digits, hyphens or underscores.')
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    payload_hash = hashlib.sha256(json.dumps(body.model_dump(), sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    # A user row lock serializes that user's creates, including matching keys in
    # different workspaces. All callers already hold their workspace lock first.
    session.scalar(select(User.id).where(User.id == user_id).with_for_update())
    record = session.get(CreationRequest, (user_id, key_hash), populate_existing=True)
    now = datetime.now(timezone.utc)
    if record is not None and record.expires_at <= now:
        session.delete(record); session.flush(); record = None
    if record is not None:
        if record.scope != scope or record.payload_hash != payload_hash:
            raise HTTPException(409, 'This retry key was already used for a different request. Use a new key for a new action.')
        return record
    return CreationRequest(user_id=user_id, key_hash=key_hash, scope=scope,
                           payload_hash=payload_hash, expires_at=now + timedelta(hours=24))


def finish_creation(session, record, resource_id):
    record.resource_id = resource_id
    session.add(record)
