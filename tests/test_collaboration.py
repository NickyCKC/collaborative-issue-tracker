from datetime import datetime, timedelta, timezone

import pytest
from tests.client import AppClient as TestClient
from sqlalchemy import select

from backend.main import app
from backend.models import Activity, Invitation, Issue, Membership
from tests.test_accounts import register


@pytest.fixture
def team(client):
    base = f'/api/workspaces/{client.workspace_id}'
    with TestClient(app) as member:
        register(member, 'team_member')
        uid = member.get('/api/auth/me').json()['user']['id']
        invitation = client.post(base + '/invitations', json={'username': 'team_member'}).json()
        assert member.post('/api/invitations/accept', json={'token': invitation['token']}).status_code == 200
        project = client.post(base + '/projects', json={'name': 'Collaboration'}).json()
        yield member, uid, base, f"/api/projects/{project['id']}"


def test_invitation_is_bound_to_username_hashed_and_single_use(client, db):
    base = f'/api/workspaces/{client.workspace_id}/invitations'
    response = client.post(base, json={'username': ' NEW_MEMBER '})
    assert response.status_code == 201
    invite = response.json()
    assert invite['username'] == 'new_member'
    assert len(invite['token']) == 43
    stored = db.get(Invitation, invite['id'])
    assert stored.token_hash != invite['token'] and len(stored.token_hash) == 64
    assert 'token' not in client.get(base).json()[0]
    assert client.post(base, json={'username': 'new_member'}).status_code == 409
    assert client.post('/api/invitations/accept', json={'token': invite['token']}).status_code == 403
    with TestClient(app) as invited:
        register(invited, 'new_member')
        assert invited.post('/api/invitations/accept', json={'token': invite['token']}).json()['role'] == 'member'
        assert invited.post('/api/invitations/accept', json={'token': invite['token']}).status_code == 400
    assert client.get(base).json() == []
    assert client.post(base, json={'username': 'new_member'}).status_code == 409


@pytest.mark.parametrize('invalid', ['expired', 'revoked'])
def test_invalidated_invitation_cannot_be_used(client, db, invalid):
    base = f'/api/workspaces/{client.workspace_id}/invitations'
    invite = client.post(base, json={'username': 'test_owner_other'}).json()
    if invalid == 'revoked':
        assert client.delete(f"{base}/{invite['id']}").status_code == 204
    else:
        db.get(Invitation, invite['id']).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    with TestClient(app) as member:
        register(member, 'test_owner_other')
        assert member.post('/api/invitations/accept', json={'token': invite['token']}).status_code == 400
    assert client.get(base).json() == []


def test_last_owner_and_member_management_permissions(client, team):
    member, uid, base, _ = team
    owner_id = client.get('/api/auth/me').json()['user']['id']
    assert client.delete(f'{base}/members/{owner_id}').status_code == 409
    assert client.put(f'{base}/members/{owner_id}', json={'role': 'member'}).status_code == 409
    assert member.post(base + '/invitations', json={'username': 'someone'}).status_code == 403
    assert member.get(base + '/invitations').status_code == 403
    assert member.delete(f'{base}/members/{owner_id}').status_code == 403
    assert member.put(f'{base}/members/{uid}', json={'role': 'owner'}).status_code == 403
    assert client.put(f'{base}/members/{uid}', json={'role': 'admin'}).status_code == 422
    assert client.put(f'{base}/members/{uid}', json={'role': 'owner'}).status_code == 200
    assert client.put(f'{base}/members/{owner_id}', json={'role': 'member'}).status_code == 200
    assert client.post(base + '/invitations', json={'username': 'someone'}).status_code == 403
    assert member.delete(f'{base}/members/{owner_id}').status_code == 204
    assert client.get(base).status_code == 404


def test_assignment_removal_and_scoped_permissions(client, team):
    member, uid, base, project = team
    issue = client.post(project + '/issues', json={'title': 'Assigned work', 'assignee_id': uid}).json()
    path = f"{project}/issues/{issue['id']}"
    assert issue['assignee_id'] == uid
    comment = member.post(path + '/comments', json={'body': 'Keep my contribution'}).json()
    assert client.delete(f'{base}/members/{uid}').status_code == 204
    assert client.get(path).json()['assignee_id'] is None
    assert client.get(path + '/comments').json()['items'][0]['id'] == comment['id']
    assert any(event['action'] == 'assignee_removed' for event in client.get(path + '/activity').json()['items'])
    assert client.put(path, json={'title': 'Bad assignment', 'assignee_id': uid}).status_code == 422
    for suffix in ['', '/comments', '/activity']:
        assert member.get(path + suffix).status_code == 404
    assert member.get(project + '/activity').status_code == 404
    assert member.post(path + '/comments', json={'body': 'Denied'}).status_code == 404


@pytest.mark.parametrize('assignee', [0, -1, 2147483648, True, '1', 999999])
def test_invalid_assignee(client, assignee):
    project = client.post(f'/api/workspaces/{client.workspace_id}/projects', json={'name': 'Assignments'}).json()
    assert client.post(f"/api/projects/{project['id']}/issues", json={'title': 'Invalid', 'assignee_id': assignee}).status_code == 422


def test_comments_author_permissions_and_activity_lifecycle(client, team):
    member, _, _, project = team
    issue = client.post(project + '/issues', json={'title': 'Discussion'}).json()
    path = f"{project}/issues/{issue['id']}"
    result = member.post(path + '/comments', json={'body': '  First note  '})
    assert result.status_code == 201
    comment = result.json()
    assert comment['body'] == 'First note'
    cp = f"{path}/comments/{comment['id']}"
    assert client.put(cp, json={'body': 'Owner overwrite'}).status_code == 403
    assert client.delete(cp).status_code == 403
    assert member.put(cp, json={'body': 'Edited note'}).status_code == 200
    assert member.delete(cp).status_code == 204
    assert client.get(path + '/comments').json()['items'] == []
    assert member.put(cp, json={'body': 'Gone'}).status_code == 404
    assert client.put(path, json={'title': 'Changed', 'priority': 'low'}).status_code == 200
    count = len(client.get(path + '/activity').json()['items'])
    assert client.put(path, json={'title': 'Changed', 'priority': 'low'}).status_code == 200
    assert len(client.get(path + '/activity').json()['items']) == count
    events = client.get(path + '/activity').json()['items']
    assert events[0]['details']['title'] == {'before': 'Discussion', 'after': 'Changed'}
    assert {e['action'] for e in events} == {'issue_created', 'issue_updated', 'comment_created', 'comment_updated', 'comment_deleted'}
    assert client.delete(path).status_code == 204
    events = client.get(project + '/activity').json()['items']
    assert events[0]['action'] == 'issue_deleted'
    assert events[0]['issue_number'] == issue['id']
    assert client.get(path + '/activity').status_code == 404


@pytest.mark.parametrize('body', ['', '   ', 'x' * 5001])
def test_invalid_comment(client, team, body):
    _, _, _, project = team
    issue = client.post(project + '/issues', json={'title': 'Notes'}).json()
    assert client.post(f"{project}/issues/{issue['id']}/comments", json={'body': body}).status_code == 422


def test_wrong_issue_outsider_and_csrf_boundaries(client, team):
    _, uid, base, project = team
    issue = client.post(project + '/issues', json={'title': 'Private'}).json()
    other = client.post(project + '/issues', json={'title': 'Other'}).json()
    path = f"{project}/issues/{issue['id']}"
    comment = client.post(path + '/comments', json={'body': 'Private note'}).json()
    assert client.delete(f"{project}/issues/{other['id']}/comments/{comment['id']}").status_code == 404
    with TestClient(app) as outsider:
        register(outsider, 'outside_team')
        for suffix in ['/comments', '/activity']:
            assert outsider.get(path + suffix).status_code == 404
        assert outsider.get(project + '/activity').status_code == 404
        assert outsider.get(base + '/invitations').status_code == 404
        assert outsider.put(f'{base}/members/{uid}', json={'role': 'owner'}).status_code == 404
        assert outsider.post(path + '/comments', json={'body': 'Denied'}).status_code == 404
    client.headers.pop('X-CSRF-Token')
    for method, url, body in [('POST', base + '/invitations', {'username': 'next_user'}), ('POST', '/api/invitations/accept', {'token': 'x'*43}), ('PUT', f'{base}/members/{uid}', {'role': 'owner'}), ('POST', path + '/comments', {'body': 'Denied'}), ('DELETE', f'{base}/members/{uid}', None)]:
        assert client.request(method, url, json=body).status_code == 403


def test_history_failure_rolls_back_issue_and_comment(client, team, db, monkeypatch):
    _, _, _, project = team
    issue = client.post(project + '/issues', json={'title': 'Original'}).json()
    path = f"{project}/issues/{issue['id']}"
    count = len(client.get(path + '/activity').json()['items'])
    def fail(*args, **kwargs):
        args[0].flush()
        raise RuntimeError('Injected history failure')
    monkeypatch.setattr('backend.main.record_activity', fail)
    with pytest.raises(RuntimeError, match='Injected'):
        client.put(path, json={'title': 'Must roll back'})
    assert client.get(path).json()['title'] == 'Original'
    assert len(client.get(path + '/activity').json()['items']) == count
    monkeypatch.setattr('backend.discussion.record_activity', fail)
    with pytest.raises(RuntimeError, match='Injected'):
        client.post(path + '/comments', json={'body': 'Must roll back'})
    assert client.get(path + '/comments').json()['items'] == []


def test_nonmember_assignee_rejected_and_foreign_invitation_cannot_be_revoked(client):
    workspace = f'/api/workspaces/{client.workspace_id}'
    project = client.post(workspace + '/projects', json={'name': 'Scoped'}).json()
    with TestClient(app) as outsider:
        register(outsider, 'another_workspace')
        uid = outsider.get('/api/auth/me').json()['user']['id']
        other = outsider.post('/api/workspaces', json={'name': 'Separate'}).json()
        invitation = outsider.post(f"/api/workspaces/{other['id']}/invitations", json={'username': 'future_member'}).json()
        assert client.delete(f"{workspace}/invitations/{invitation['id']}").status_code == 404
        assert client.post(f"/api/projects/{project['id']}/issues", json={'title': 'Invalid', 'assignee_id': uid}).status_code == 422


def test_new_routes_require_sign_in(client):
    workspace = f'/api/workspaces/{client.workspace_id}'
    project = client.post(workspace + '/projects', json={'name': 'Private'}).json()
    issue = client.post(f"/api/projects/{project['id']}/issues", json={'title': 'Private'}).json()
    path = f"/api/projects/{project['id']}/issues/{issue['id']}"
    with TestClient(app) as anonymous:
        for method, url, body in [
            ('GET', workspace + '/invitations', None),
            ('POST', workspace + '/invitations', {'username': 'new_user'}),
            ('POST', '/api/invitations/accept', {'token': 'a'*43}),
            ('PUT', workspace + '/members/1', {'role': 'owner'}),
            ('DELETE', workspace + '/members/1', None),
            ('GET', path + '/comments', None), ('POST', path + '/comments', {'body': 'Denied'}),
            ('PUT', path + '/comments/1', {'body': 'Denied'}), ('DELETE', path + '/comments/1', None),
            ('GET', path + '/activity', None), ('GET', f"/api/projects/{project['id']}/activity", None),
        ]:
            assert anonymous.request(method, url, json=body).status_code == 401
