import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.database import ROOT, database_url, get_session
from backend.main import app
from backend.models import Activity, Comment, Issue, Notification, NotificationJob, Project, User, Workspace
from backend.worker import MAX_ATTEMPTS, run_once
from tests.client import AppClient
from tests.test_accounts import register


@pytest.fixture
def delivery_team(engine):
    """Committed test-only rows are visible to the API and independent workers."""
    def sessions():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[get_session] = sessions
    users, workspaces = [], []
    try:
        with AppClient(app) as owner, AppClient(app) as member:
            register(owner, 'notify_owner_' + uuid4().hex[:12])
            register(member, 'notify_member_' + uuid4().hex[:12])
            owner_id = owner.get('/api/auth/me').json()['user']['id']
            member_info = member.get('/api/auth/me').json()['user']
            users.extend([owner_id, member_info['id']])
            wid = owner.post('/api/workspaces', json={'name': 'Notification fixtures'}).json()['id']; workspaces.append(wid)
            base = f'/api/workspaces/{wid}'
            code = owner.post(base + '/invitations', json={'username': member_info['username']}).json()['token']
            assert member.post('/api/invitations/accept', json={'token': code}).status_code == 200
            pid = owner.post(base + '/projects', json={'name': 'Notifications'}).json()['id']
            issue = owner.post(f'/api/projects/{pid}/issues', json={'title': 'Assigned work', 'assignee_id': member_info['id']}).json()
            yield dict(owner=owner, member=member, wid=wid, pid=pid, iid=issue['id'], uid=member_info['id'], workspaces=workspaces,
                       base=base, path=f"/api/projects/{pid}/issues/{issue['id']}")
    finally:
        app.dependency_overrides.clear()
        with Session(engine) as session, session.begin():
            project_ids = select(Project.id).where(Project.workspace_id.in_(workspaces))
            session.execute(delete(Issue).where(Issue.project_id.in_(project_ids)))
            session.execute(delete(Project).where(Project.workspace_id.in_(workspaces)))
            session.execute(delete(Workspace).where(Workspace.id.in_(workspaces)))
            session.execute(delete(User).where(User.id.in_(users)))


def only_job(engine, wid):
    with Session(engine) as session:
        return session.scalars(select(NotificationJob).where(NotificationJob.workspace_id == wid)).one()


def test_delivery_is_deferred_durable_scoped_and_readable(engine, delivery_team):
    t = delivery_team
    assert t['member'].get('/api/notifications').json()['items'] == []
    jobs = t['owner'].get(t['base'] + '/notification-jobs').json()
    assert jobs['counts']['pending'] == 1 and jobs['items'][0]['attempts'] == 0
    assert run_once(engine)
    inbox = t['member'].get('/api/notifications').json()['items']
    assert len(inbox) == 1 and inbox[0]['kind'] == 'assignment' and inbox[0]['issue_id'] == t['iid']
    assert t['owner'].get('/api/notifications').json()['items'] == []
    path = f"/api/notifications/{inbox[0]['id']}/read"
    assert t['owner'].put(path).status_code == 404
    assert t['member'].put(path).status_code == 204
    read_at = t['member'].get('/api/notifications').json()['items'][0]['read_at']
    assert read_at is not None
    assert t['member'].put(path).status_code == 204
    assert t['member'].get('/api/notifications').json()['items'][0]['read_at'] == read_at
    assert not run_once(engine)
    assert only_job(engine, t['wid']).attempts == 1
    assert t['owner'].get(t['base'] + '/notification-jobs').json()['counts']['delivered'] == 1


def test_comments_and_replays_enqueue_once_without_self_notifications(engine, delivery_team):
    t = delivery_team
    run_once(engine)
    key = uuid4().hex
    cp = t['path'] + '/comments'
    first = t['member'].post(cp, json={'body': 'New discussion'}, headers={'Idempotency-Key': key})
    assert first.status_code == 201
    assert t['member'].post(cp, json={'body': 'New discussion'}, headers={'Idempotency-Key': key}).json()['id'] == first.json()['id']
    assert run_once(engine)
    assert len(t['owner'].get('/api/notifications').json()['items']) == 1
    assert len(t['member'].get('/api/notifications').json()['items']) == 1
    assert not run_once(engine)
    assert t['owner'].get(t['base'] + '/notification-jobs').json()['counts']['delivered'] == 2


def test_partial_delivery_failures_retry_with_backoff_then_stop_and_owner_can_retry(engine, delivery_team):
    t = delivery_team
    def fail(session, job):
        session.add(Notification(job_id=job.id)); session.flush()
        raise RuntimeError('sensitive provider message must never be saved')
    now = datetime.now(timezone.utc)
    assert run_once(engine, deliver=fail, now=now)
    job = only_job(engine, t['wid'])
    assert job.state == 'pending' and job.attempts == 1
    assert job.available_at == now + timedelta(seconds=2)
    assert not run_once(engine, now=now)
    for attempt in range(2, MAX_ATTEMPTS + 1):
        assert run_once(engine, deliver=fail, now=job.available_at)
        job = only_job(engine, t['wid'])
        assert job.attempts == attempt
    assert job.state == 'failed'
    assert 'sensitive' not in job.last_error
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Notification).where(Notification.job_id == job.id)) == 0
    assert not run_once(engine, now=now + timedelta(days=1))
    path = t['base'] + f'/notification-jobs/{job.id}/retry'
    assert t['member'].post(path).status_code == 403
    assert t['owner'].get(t['base'] + '/notification-jobs', params={'state': 'failed'}).json()['counts']['failed'] == 1
    assert t['owner'].post(path).status_code == 200
    assert t['owner'].post(path).status_code == 409
    assert run_once(engine)
    assert only_job(engine, t['wid']).attempts == 1
    assert len(t['member'].get('/api/notifications').json()['items']) == 1


@pytest.mark.parametrize('reason', ['removed', 'unassigned', 'deleted_issue', 'deleted_comment'])
def test_worker_cancels_obsolete_jobs(engine, delivery_team, reason):
    t = delivery_team
    if reason == 'removed':
        assert t['owner'].delete(t['base'] + f"/members/{t['uid']}").status_code == 204
    elif reason == 'unassigned':
        assert t['owner'].put(t['path'], json={'title': 'Unassigned'}).status_code == 200
    elif reason == 'deleted_issue':
        assert t['owner'].delete(t['path']).status_code == 204
    else:
        run_once(engine)
        comment = t['owner'].post(t['path'] + '/comments', json={'body': 'Transient note'}).json()
        assert t['owner'].delete(t['path'] + f"/comments/{comment['id']}").status_code == 204
    assert run_once(engine)
    jobs = t['owner'].get(t['base'] + '/notification-jobs').json()
    assert jobs['counts']['cancelled'] == 1
    assert not run_once(engine)


def test_notification_access_rechecked_after_removal_and_csrf_enforced(engine, delivery_team):
    t = delivery_team
    run_once(engine)
    item = t['member'].get('/api/notifications').json()['items'][0]
    assert t['member'].get(t['base'] + '/notification-jobs').status_code == 403
    assert t['member'].get('/api/notifications?limit=101').status_code == 422
    assert t['owner'].get(t['base'] + '/notification-jobs?state=invalid').status_code == 422
    with AppClient(app) as anonymous:
        assert anonymous.get('/api/notifications').status_code == 401
        assert anonymous.put(f"/api/notifications/{item['id']}/read").status_code == 401
    token = t['member'].headers.pop('X-CSRF-Token')
    assert t['member'].put(f"/api/notifications/{item['id']}/read").status_code == 403
    t['member'].headers['X-CSRF-Token'] = token
    assert t['owner'].delete(t['base'] + f"/members/{t['uid']}").status_code == 204
    assert t['member'].get('/api/notifications').json()['items'] == []
    assert t['member'].put(f"/api/notifications/{item['id']}/read").status_code == 404
    assert t['member'].get(t['base'] + '/notification-jobs').status_code == 404


def test_enqueue_failure_rolls_back_issue_history_and_job(engine, delivery_team, monkeypatch):
    t = delivery_team
    def fail(*args):
        raise RuntimeError('Injected enqueue failure')
    monkeypatch.setattr('backend.activity.enqueue_notifications', fail)
    with pytest.raises(RuntimeError, match='Injected'):
        t['owner'].post(f"/api/projects/{t['pid']}/issues", json={'title': 'Rollback', 'assignee_id': t['uid']})
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Issue).where(Issue.project_id == t['pid'])) == 1
        assert session.scalar(select(func.count()).select_from(Activity).where(Activity.workspace_id == t['wid'])) == 1
        assert session.scalar(select(func.count()).select_from(NotificationJob).where(NotificationJob.workspace_id == t['wid'])) == 1


def test_two_workers_cannot_duplicate_delivery(engine, delivery_team):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run_once(engine), [1, 2]))
    assert results.count(True) == 1
    with Session(engine) as session:
        job = session.scalar(select(NotificationJob).where(NotificationJob.workspace_id == delivery_team['wid']))
        assert session.scalar(select(func.count()).select_from(Notification).where(Notification.job_id == job.id)) == 1


def test_notification_pages_and_job_scope(engine, delivery_team):
    t = delivery_team
    for number in range(2):
        assert t['owner'].post(t['path'] + '/comments', json={'body': f'Note {number}'}).status_code == 201
    for _ in range(3):
        assert run_once(engine)
    seen, cursor = [], None
    while True:
        params = {'limit': 1}
        if cursor:
            params['before_id'] = cursor
        page = t['member'].get('/api/notifications', params=params).json()
        seen.extend(item['id'] for item in page['items'])
        cursor = page['next_before_id']
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == 3
    first = t['owner'].get(t['base'] + '/notification-jobs?limit=1&state=delivered').json()
    second = t['owner'].get(t['base'] + f"/notification-jobs?limit=1&before_id={first['next_before_id']}").json()
    assert first['items'][0]['id'] != second['items'][0]['id']
    other = t['owner'].post('/api/workspaces', json={'name': 'Other workspace'}).json()['id']
    t['workspaces'].append(other)
    assert t['owner'].post(f"/api/workspaces/{other}/notification-jobs/{first['items'][0]['id']}/retry").status_code == 404
    assert t['owner'].get(f'/api/workspaces/{other}/notification-jobs').json()['items'] == []


def test_delivery_can_safely_finish_an_existing_receipt(engine, delivery_team):
    job = only_job(engine, delivery_team['wid'])
    with Session(engine) as session, session.begin():
        session.add(Notification(job_id=job.id))
    assert run_once(engine)
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Notification).where(Notification.job_id == job.id)) == 1
        assert session.get(NotificationJob, job.id).state == 'delivered'


def test_worker_process_crash_before_commit_recovers_on_restart(engine, delivery_team):
    env = dict(os.environ, DATABASE_URL=database_url(test=True))
    # Abrupt exit after an inbox INSERT is flushed: neither the receipt nor its
    # job state can commit. No test-only failure switch exists in the real CLI.
    code = '''
import os
from backend.database import get_engine
from backend.worker import deliver_inbox, run_once
def crash_after_insert(session, job):
    deliver_inbox(session, job)
    session.flush()
    os._exit(17)
run_once(get_engine(), deliver=crash_after_insert)
raise SystemExit('No eligible job reached the crash hook.')
'''
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env, capture_output=True, timeout=20)
    assert result.returncode == 17
    job = only_job(engine, delivery_team['wid'])
    assert job.state == 'pending' and job.attempts == 0
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Notification).where(Notification.job_id == job.id)) == 0
    for _ in range(2):
        completed = subprocess.run([sys.executable, '-m', 'backend.worker', '--once'], cwd=ROOT, env=env, capture_output=True, timeout=20)
        assert completed.returncode == 0, completed.stderr.decode(errors='replace')
    job = only_job(engine, delivery_team['wid'])
    assert job.state == 'delivered' and job.attempts == 1
    assert len(delivery_team['member'].get('/api/notifications').json()['items']) == 1
