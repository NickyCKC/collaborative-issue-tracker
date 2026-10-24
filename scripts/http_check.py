"""Exercise the real frontend proxy/API; remove only records created by this run."""
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

BASE = 'http://127.0.0.1:5173'


def request(path, method='GET', body=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request(BASE + path, data=data, method=method, headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=10) as response:
        payload = response.read()
        return json.loads(payload) if payload else None


project_id = None
issue_id = None
try:
    with urlopen(BASE, timeout=10) as response:
        assert response.status == 200 and b'Issue Tracker' in response.read()
    assert request('/api/health')['database'] == 'postgresql'
    project = request('/api/projects', 'POST', {'name': f'HTTP check {uuid4().hex[:8]}', 'description': 'Temporary verification fixture'})
    project_id = project['id']
    project_path = f'/api/projects/{project_id}'
    project = request(project_path, 'PUT', {'name': project['name'], 'description': 'Updated through the frontend proxy'})
    assert request(project_path)['description'] == project['description']
    issue = request(project_path + '/issues', 'POST', {'title': 'Verify real HTTP flow'})
    issue_id = issue['id']
    issue_path = f'{project_path}/issues/{issue_id}'
    updated = request(issue_path, 'PUT', {'title': issue['title'], 'description': 'Persisted', 'status': 'done', 'priority': 'high'})
    assert updated['status'] == 'done'
    assert request(issue_path)['priority'] == 'high'
    try:
        request(project_path, 'DELETE')
        raise AssertionError('Nonempty project deletion unexpectedly succeeded')
    except HTTPError as error:
        assert error.code == 409
    print('PASS: served frontend, PostgreSQL health, project/issue CRUD and deletion guard over real HTTP.')
finally:
    if issue_id is not None:
        request(f'/api/projects/{project_id}/issues/{issue_id}', 'DELETE')
    if project_id is not None:
        request(f'/api/projects/{project_id}', 'DELETE')
