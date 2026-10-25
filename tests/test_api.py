import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def create_project(client, name='Website launch'):
    response = client.post(f'/api/workspaces/{client.workspace_id}/projects', json={'name': name, 'description': 'Launch checklist'})
    assert response.status_code == 201
    return response.json()['id']


def test_health_and_workspace(client):
    assert client.get('/api/health').json() == {'status': 'ok', 'database': 'postgresql'}
    assert client.get(f'/api/workspaces/{client.workspace_id}').json() == {'id': client.workspace_id, 'name': 'Test workspace', 'role': 'owner', 'version': 1}


def test_project_lifecycle(client):
    project_id = create_project(client, '  Website launch  ')
    path = f'/api/projects/{project_id}'
    assert client.get(path).json()['name'] == 'Website launch'
    assert any(item['id'] == project_id for item in client.get(f'/api/workspaces/{client.workspace_id}/projects').json())
    updated = client.put(path, json={'name': 'Launch v2', 'description': 'Updated'})
    assert updated.status_code == 200
    assert updated.json()['description'] == 'Updated'
    assert updated.json()['created_at'].endswith('Z') or '+00:00' in updated.json()['created_at']
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


@pytest.mark.parametrize('body', [
    {'name': ''}, {'name': '   '}, {'name': 'x' * 81},
    {'name': 'Valid', 'description': 'x' * 5001}, {'name': 'Valid', 'workspace_id': 2},
])
def test_invalid_project_rejected(client, body):
    assert client.post(f'/api/workspaces/{client.workspace_id}/projects', json=body).status_code == 422


def test_issue_lifecycle_and_project_isolation(client):
    first = create_project(client)
    second = create_project(client, 'Other project')
    path = f'/api/projects/{first}/issues'
    response = client.post(path, json={'title': '  Fix checkout  ', 'description': 'Reproduction steps'})
    assert response.status_code == 201
    issue = response.json()
    assert issue['title'] == 'Fix checkout'
    assert issue['status'] == 'todo'
    assert issue['priority'] == 'medium'
    item_path = f"{path}/{issue['id']}"
    assert client.get(item_path).status_code == 200
    assert client.get(path).json()['items'][0]['id'] == issue['id']
    assert client.get(f'/api/projects/{second}/issues').json()['items'] == []
    wrong_path = f"/api/projects/{second}/issues/{issue['id']}"
    assert client.get(wrong_path).status_code == 404
    assert client.put(wrong_path, json={'title': 'Overwrite'}).status_code == 404
    assert client.delete(wrong_path).status_code == 404
    updated = client.put(item_path, json={'title': 'Fix checkout', 'description': 'Resolved', 'status': 'done', 'priority': 'high'})
    assert updated.status_code == 200
    assert updated.json()['status'] == 'done'
    assert updated.json()['priority'] == 'high'
    assert client.delete(item_path).status_code == 204
    assert client.get(item_path).status_code == 404
    assert client.get(path).json()['items'] == []


@pytest.mark.parametrize('body', [
    {'title': ''}, {'title': '  '}, {'title': 'x' * 161},
    {'title': 'Valid', 'status': 'invalid'}, {'title': 'Valid', 'priority': 'urgent'},
    {'title': 'Valid', 'project_id': 123}, {'title': 'Valid', 'description': 'x' * 5001},
])
def test_invalid_issue_rejected(client, body):
    project_id = create_project(client)
    assert client.post(f'/api/projects/{project_id}/issues', json=body).status_code == 422


def test_nonempty_project_cannot_be_deleted(client):
    project_id = create_project(client)
    path = f'/api/projects/{project_id}'
    issue = client.post(f'{path}/issues', json={'title': 'Keep this work'}).json()
    assert client.delete(path).status_code == 409
    assert client.get(path).status_code == 200
    assert len(client.get(f'{path}/issues').json()['items']) == 1
    assert client.delete(f"{path}/issues/{issue['id']}").status_code == 204
    assert client.delete(path).status_code == 204


def test_missing_resources(client):
    for method in ['get', 'delete']:
        assert getattr(client, method)('/api/projects/2147483647').status_code == 404
    assert client.put('/api/projects/2147483647', json={'name': 'Missing'}).status_code == 404
    assert client.post('/api/projects/2147483647/issues', json={'title': 'Missing'}).status_code == 404
    assert client.get('/api/projects/2147483647/issues').status_code == 404


@pytest.mark.parametrize('identifier', ['0', '-1', '2147483648', 'not-an-id'])
def test_invalid_identifiers_rejected(client, identifier):
    assert client.get(f'/api/projects/{identifier}').status_code == 422


def test_database_constraints_reject_orphans_and_invalid_status(engine):
    # A bad direct writer must not bypass the API's constraints.
    with engine.connect() as connection:
        transaction = connection.begin()
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO issues (project_id, title, description, status, priority) VALUES (2147483647, 'Orphan', '', 'todo', 'low')"))
        transaction.rollback()
    with engine.connect() as connection:
        transaction = connection.begin()
        project_id = connection.execute(text("INSERT INTO projects (workspace_id, name, description) VALUES (1, 'Constraint test', '') RETURNING id")).scalar_one()
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO issues (project_id, title, description, status, priority) VALUES (:id, 'Invalid', '', 'unknown', 'low')"), {'id': project_id})
        transaction.rollback()
