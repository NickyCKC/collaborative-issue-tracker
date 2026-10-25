import pytest
from tests.client import AppClient as TestClient
from sqlalchemy import select

from backend.main import app
from backend.models import Membership, User
from scripts.local_membership import grant_access
from tests.test_accounts import register


def test_new_account_cannot_see_legacy_development_data(anonymous):
    register(anonymous)
    assert anonymous.get('/api/workspaces').json() == []
    assert anonymous.get('/api/workspaces/1').status_code == 404


def test_workspace_creation_assigns_owner_and_rename(client):
    path = f'/api/workspaces/{client.workspace_id}'
    assert client.workspace_id > 1  # legacy explicit ID cannot collide
    assert client.get('/api/workspaces').json() == [{'id': client.workspace_id, 'name': 'Test workspace', 'role': 'owner', 'version': 1}]
    assert client.put(path, json={'name': 'Renamed'}).json()['name'] == 'Renamed'
    members = client.get(path + '/members').json()
    assert len(members) == 1 and members[0]['role'] == 'owner'
    assert set(members[0]) == {'user_id', 'username', 'role'}


@pytest.mark.parametrize('name', ['', '   ', 'x' * 81])
def test_invalid_workspace_names(client, name):
    assert client.post('/api/workspaces', json={'name': name}).status_code == 422


def test_clients_cannot_assign_owner_or_member_roles_in_payload(client):
    assert client.post('/api/workspaces', json={'name': 'No escalation', 'role': 'owner', 'user_id': 1}).status_code == 422


def test_outsider_cannot_read_or_change_any_workspace_resource(client):
    workspace = f'/api/workspaces/{client.workspace_id}'
    project = client.post(workspace + '/projects', json={'name': 'Private project'}).json()
    project_path = f"/api/projects/{project['id']}"
    issue = client.post(project_path + '/issues', json={'title': 'Private issue'}).json()
    issue_path = f"{project_path}/issues/{issue['id']}"
    cases = [
        ('GET', workspace, None), ('PUT', workspace, {'name': 'Stolen'}),
        ('GET', workspace + '/members', None), ('GET', workspace + '/projects', None),
        ('POST', workspace + '/projects', {'name': 'Injected'}),
        ('GET', project_path, None), ('PUT', project_path, {'name': 'Changed'}), ('DELETE', project_path, None),
        ('GET', project_path + '/issues', None), ('POST', project_path + '/issues', {'title': 'Injected'}),
        ('GET', issue_path, None), ('PUT', issue_path, {'title': 'Changed'}), ('DELETE', issue_path, None),
    ]
    with TestClient(app) as outsider:
        register(outsider, 'outsider_user')
        assert outsider.get('/api/workspaces').json() == []
        for method, path, body in cases:
            response = outsider.request(method, path, json=body)
            assert response.status_code == 404, (method, path, response.text)
            assert 'Private' not in response.text
    assert client.get(project_path).json()['name'] == 'Private project'
    assert client.get(issue_path).json()['title'] == 'Private issue'


def test_member_reads_project_and_edits_issues_but_cannot_manage_workspace_or_projects(client, db):
    workspace = f'/api/workspaces/{client.workspace_id}'
    project = client.post(workspace + '/projects', json={'name': 'Shared project'}).json()
    project_path = f"/api/projects/{project['id']}"
    with TestClient(app) as member:
        register(member, 'team_member')
        assert grant_access(db, client.workspace_id, 'team_member') == 'member'
        assert member.get(workspace).json()['role'] == 'member'
        assert len(member.get(workspace + '/members').json()) == 2
        assert member.get(project_path).status_code == 200
        assert member.post(workspace + '/projects', json={'name': 'Forbidden'}).status_code == 403
        assert member.put(workspace, json={'name': 'Forbidden'}).status_code == 403
        assert member.put(project_path, json={'name': 'Forbidden'}).status_code == 403
        assert member.delete(project_path).status_code == 403
        issue = member.post(project_path + '/issues', json={'title': 'Member work'}).json()
        issue_path = f"{project_path}/issues/{issue['id']}"
        assert member.put(issue_path, json={'title': 'Updated', 'status': 'done'}).status_code == 200
        assert client.get(issue_path).json()['status'] == 'done'
        assert member.delete(issue_path).status_code == 204


def test_membership_is_rechecked_on_each_request(client, db):
    membership = db.get(Membership, (client.workspace_id, client.get('/api/auth/me').json()['user']['id']))
    membership.role = 'member'
    db.commit()
    assert client.post(f'/api/workspaces/{client.workspace_id}/projects', json={'name': 'Denied'}).status_code == 403
    db.delete(membership)
    db.commit()
    assert client.get(f'/api/workspaces/{client.workspace_id}/projects').status_code == 404


def test_operator_claim_is_explicit_and_cannot_be_reassigned(anonymous, db):
    register(anonymous)
    assert grant_access(db, 1, 'account_one', claim_legacy=True) == 'owner'
    assert anonymous.get('/api/workspaces/1').status_code == 200
    with pytest.raises(ValueError, match='unclaimed'):
        grant_access(db, 1, 'account_one', claim_legacy=True)
    with pytest.raises(ValueError):
        grant_access(db, 999999, 'account_one', claim_legacy=True)


def test_local_member_provisioning_is_idempotent_and_preserves_owner(client, db):
    assert grant_access(db, client.workspace_id, 'test_owner') == 'owner'
    with TestClient(app) as member:
        register(member, 'team_member')
        assert grant_access(db, client.workspace_id, 'team_member') == 'member'
        assert grant_access(db, client.workspace_id, 'team_member') == 'member'
    members = db.scalars(select(Membership).where(Membership.workspace_id == client.workspace_id)).all()
    assert len(members) == 2


def test_invalid_membership_role_is_rejected_by_database(client, db):
    from sqlalchemy.exc import IntegrityError
    user_id = client.get('/api/auth/me').json()['user']['id']
    db.get(Membership, (client.workspace_id, user_id)).role = 'admin'
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
