from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.discussion import add_comment
from backend.main import create_issue, update_issue
from backend.models import Activity, Comment, Issue, Membership, Project, User, Workspace
from backend.schemas import CommentInput, IssueInput


@pytest.fixture
def committed(engine):
    with Session(engine) as session:
        user = User(username='race_' + uuid4().hex[:20], password_hash='unused')
        workspace = Workspace(name='Request race fixtures')
        session.add_all([user, workspace]); session.flush()
        project = Project(workspace_id=workspace.id, name='Race'); session.add(project); session.flush()
        issue = Issue(project_id=project.id, title='Original'); session.add(issue)
        session.add(Membership(workspace_id=workspace.id, user_id=user.id, role='owner')); session.commit()
        ids = dict(uid=user.id, wid=workspace.id, pid=project.id, iid=issue.id)
    try:
        yield ids
    finally:
        with Session(engine) as session:
            session.execute(delete(Activity).where(Activity.workspace_id == ids['wid']))
            session.execute(delete(Issue).where(Issue.project_id == ids['pid']))
            session.execute(delete(Project).where(Project.id == ids['pid']))
            session.execute(delete(Membership).where(Membership.workspace_id == ids['wid']))
            session.execute(delete(Workspace).where(Workspace.id == ids['wid']))
            session.execute(delete(User).where(User.id == ids['uid'])); session.commit()


def parallel(engine, action):
    barrier = Barrier(2)
    def run(number):
        with Session(engine) as session:
            session.execute(select(1))
            barrier.wait(timeout=10)
            try:
                return 200, action(session, number)
            except HTTPException as error:
                session.rollback(); return error.status_code, None
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(run, [1, 2]))


def test_two_stale_updates_have_one_winner(engine, committed):
    ids = committed
    def action(session, number):
        result = update_issue(ids['pid'], ids['iid'], IssueInput(title=f'Writer {number}'),
            SimpleNamespace(user_id=ids['uid']), session, if_match='"1"')
        return result.version
    result = parallel(engine, action)
    assert sorted(status for status, _ in result) == [200, 412]
    with Session(engine) as session:
        assert session.get(Issue, ids['iid']).version == 2
        assert session.scalar(select(func.count()).select_from(Activity).where(Activity.issue_id == ids['iid'])) == 1


@pytest.mark.parametrize('resource', ['issue', 'comment'])
def test_simultaneous_same_key_creates_have_one_effect(engine, committed, resource):
    ids, key = committed, uuid4().hex
    def action(session, number):
        auth = SimpleNamespace(user_id=ids['uid'])
        if resource == 'issue':
            return create_issue(ids['pid'], IssueInput(title='Exactly one effect'), auth, session, idempotency_key=key).id
        return add_comment(ids['pid'], ids['iid'], CommentInput(body='Exactly one effect'), auth, session, idempotency_key=key)['id']
    result = parallel(engine, action)
    assert all(status == 200 for status, _ in result)
    assert result[0][1] == result[1][1]
    with Session(engine) as session:
        model = Issue if resource == 'issue' else Comment
        conditions = [Issue.project_id == ids['pid'], Issue.title == 'Exactly one effect'] if resource == 'issue' else [Comment.issue_id == ids['iid']]
        assert session.scalar(select(func.count()).select_from(model).where(*conditions)) == 1
        action_name = 'issue_created' if resource == 'issue' else 'comment_created'
        assert session.scalar(select(func.count()).select_from(Activity).where(Activity.workspace_id == ids['wid'], Activity.action == action_name)) == 1
