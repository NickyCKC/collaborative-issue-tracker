"""Use independent committed PostgreSQL connections to exercise the owner lock."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.models import Membership, User, Workspace
from backend.schemas import RoleInput
from backend.teams import change_role, remove_member


@pytest.mark.parametrize('operation', ['demote', 'remove'])
def test_simultaneous_owner_changes_cannot_remove_last_owner(engine, operation):
    with Session(engine) as session:
        users = [User(username='race_' + uuid4().hex[:20], password_hash='unused') for _ in range(2)]
        workspace = Workspace(name='Concurrency check')
        session.add_all([*users, workspace]); session.flush()
        ids, wid = [user.id for user in users], workspace.id
        session.add_all([Membership(workspace_id=wid, user_id=uid, role='owner') for uid in ids])
        session.commit()
    barrier = Barrier(2)
    def demote(uid):
        with Session(engine) as session:
            session.execute(select(Workspace.id).where(Workspace.id == wid))
            barrier.wait(timeout=10)
            try:
                if operation == 'demote':
                    change_role(wid, uid, RoleInput(role='member'), SimpleNamespace(user_id=uid), session)
                else:
                    remove_member(wid, uid, SimpleNamespace(user_id=uid), session)
                return 200
            except HTTPException as error:
                session.rollback()
                return error.status_code
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(demote, ids))
        assert sorted(results) == [200, 409]
        with Session(engine) as session:
            assert len(session.scalars(select(Membership).where(Membership.workspace_id == wid, Membership.role == 'owner')).all()) == 1
    finally:
        with Session(engine) as session:
            session.execute(delete(Membership).where(Membership.workspace_id == wid))
            session.execute(delete(Workspace).where(Workspace.id == wid))
            session.execute(delete(User).where(User.id.in_(ids)))
            session.commit()
