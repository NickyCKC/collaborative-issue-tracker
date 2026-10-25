"""Real HTTP checks through Vite. Uses and removes only its own fictional fixtures."""
import secrets
import subprocess
import sys
import time

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.database import ROOT, get_engine
from backend.models import Issue, Membership, Project, User, Workspace

BASE = 'http://127.0.0.1:5173'
user_ids = []
workspace_ids = []
password = secrets.token_urlsafe(24)
suffix = secrets.token_hex(4)


def register(client, username):
    response = client.post('/api/auth/register', json={'username': username, 'password': password})
    assert response.status_code == 201
    user_ids.append(response.json()['user']['id'])
    client.headers['X-CSRF-Token'] = response.json()['csrf_token']


def deliver_and_read(client, kind):
    result = subprocess.run([sys.executable, '-m', 'backend.worker', '--drain'], cwd=ROOT, capture_output=True, timeout=20)
    assert result.returncode == 0, 'Notification worker process failed.'
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        items = client.get('/api/notifications').json()['items']
        matching = [item for item in items if item['kind'] == kind]
        if matching:
            return matching[0]
        time.sleep(0.1)
    raise AssertionError('Notification was not delivered within the local verification window.')


def version(client, path):
    response = client.get(path)
    assert response.status_code == 200
    return {'If-Match': f'"{response.json()["version"]}"'}


try:
    with httpx.Client(base_url=BASE, timeout=15) as owner, httpx.Client(base_url=BASE, timeout=15) as member:
        assert owner.get('/').status_code == 200
        assert owner.get('/api/health').json()['database'] == 'postgresql'
        assert owner.get('/api/workspaces').status_code == 401
        register(owner, 'http_owner_' + suffix)
        register(member, 'http_member_' + suffix)
        response = owner.post('/api/workspaces', json={'name': 'Temporary HTTP verification'})
        assert response.status_code == 201
        workspace_id = response.json()['id']
        workspace_ids.append(workspace_id)
        workspace_path = f'/api/workspaces/{workspace_id}'
        project = owner.post(workspace_path + '/projects', json={'name': 'HTTP check'}).json()
        project_path = f"/api/projects/{project['id']}"
        issue_key = secrets.token_hex(16)
        issue = owner.post(project_path + '/issues', json={'title': 'Verify authenticated HTTP'}, headers={'Idempotency-Key': issue_key}).json()
        replay = owner.post(project_path + '/issues', json={'title': 'Verify authenticated HTTP'}, headers={'Idempotency-Key': issue_key})
        assert replay.json()['id'] == issue['id']
        filtered = owner.get(project_path + '/issues', params={'q': 'authenticated', 'status': 'todo', 'unassigned': True, 'limit': 1}).json()
        assert filtered['total'] == 1 and filtered['items'][0]['id'] == issue['id']
        issue_path = f"{project_path}/issues/{issue['id']}"
        assert member.get(workspace_path).status_code == 404
        assert member.get(project_path).status_code == 404
        assert member.put(issue_path, json={'title': 'Forbidden'}).status_code == 404
        invitation = owner.post(workspace_path + '/invitations', json={'username': 'http_member_' + suffix})
        assert invitation.status_code == 201
        token = invitation.json()['token']
        assert member.post('/api/invitations/accept', json={'token': token}).status_code == 200
        assert member.post('/api/invitations/accept', json={'token': token}).status_code == 400
        member_id = member.get('/api/auth/me').json()['user']['id']
        assert owner.put(issue_path, headers=version(owner, issue_path), json={'title': 'Assigned', 'assignee_id': member_id}).status_code == 200
        assert owner.get(issue_path).json()['assignee_id'] == member_id
        assignment_notification = deliver_and_read(member, 'assignment')
        assert assignment_notification['issue_id'] == issue['id']
        assert member.put(f"/api/notifications/{assignment_notification['id']}/read").status_code == 204
        assert member.get(workspace_path + '/notification-jobs').status_code == 403
        assert owner.get(workspace_path + '/notification-jobs').json()['counts']['delivered'] >= 1
        comment = member.post(issue_path + '/comments', headers={'Idempotency-Key': secrets.token_hex(16)}, json={'body': 'HTTP discussion'}).json()
        assert deliver_and_read(owner, 'comment')['issue_id'] == issue['id']
        comment_path = issue_path + f"/comments/{comment['id']}"
        assert owner.put(comment_path, json={'body': 'Forbidden'}).status_code == 403
        assert member.put(comment_path, headers=version(member, comment_path), json={'body': 'Revised HTTP discussion'}).status_code == 200
        assert member.delete(comment_path, headers=version(member, comment_path)).status_code == 204
        assert any(event['action'] == 'comment_deleted' for event in owner.get(issue_path + '/activity').json()['items'])
        assert member.get(workspace_path).json()['role'] == 'member'
        assert member.post(workspace_path + '/projects', json={'name': 'Forbidden'}).status_code == 403
        assert member.put(issue_path, headers=version(member, issue_path), json={'title': 'Verified', 'status': 'done', 'priority': 'high', 'assignee_id': member_id}).status_code == 200
        assert owner.get(issue_path).json()['status'] == 'done'
        assert owner.put(issue_path, headers={'If-Match': '"1"'}, json={'title': 'Stale overwrite'}).status_code == 412
        assert owner.get(issue_path).json()['title'] == 'Verified'
        assert owner.delete(project_path, headers=version(owner, project_path)).status_code == 409
        assert owner.put(workspace_path, headers=version(owner, workspace_path), json={'name': 'Verified workspace'}).status_code == 200
        assert owner.delete(workspace_path + f'/members/{member_id}').status_code == 204
        assert owner.get(issue_path).json()['assignee_id'] is None
        assert member.get(issue_path).status_code == 404
        assert member.get('/api/notifications').json()['items'] == []
        owner_id = owner.get('/api/auth/me').json()['user']['id']
        assert owner.delete(workspace_path + f'/members/{owner_id}').status_code == 409
        assert member.post('/api/auth/logout').status_code == 204
        assert member.get('/api/auth/me').status_code == 401
        assert owner.delete(issue_path, headers=version(owner, issue_path)).status_code == 204
        assert owner.get(project_path + '/activity').json()['items'][0]['action'] == 'issue_deleted'
        assert owner.delete(project_path, headers=version(owner, project_path)).status_code == 204
        print('PASS: real HTTP registration, sessions, workspace isolation, invitations, assignment, board-equivalent updates, comments/history, removal, last-owner protection, search, version conflicts, duplicate-create protection, separate-process notifications/read state, CRUD, and logout.')
finally:
    # Operator cleanup is intentionally not an account/workspace deletion API.
    # Every ID below came from records created by this run; existing data is untouched.
    with Session(get_engine()) as db, db.begin():
        project_ids = select(Project.id).where(Project.workspace_id.in_(workspace_ids))
        db.execute(delete(Issue).where(Issue.project_id.in_(project_ids)))
        db.execute(delete(Project).where(Project.workspace_id.in_(workspace_ids)))
        db.execute(delete(Workspace).where(Workspace.id.in_(workspace_ids)))
        db.execute(delete(User).where(User.id.in_(user_ids)))
