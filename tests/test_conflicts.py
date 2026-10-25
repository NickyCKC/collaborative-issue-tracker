from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select

from backend.models import CreationRequest
from tests.test_api import create_project


def test_stale_edit_delete_and_missing_preconditions(client):
    pid = create_project(client)
    path = f'/api/projects/{pid}/issues'
    issue = client.post(path, json={'title': 'Opened in two windows'}).json()
    path += f"/{issue['id']}"
    client.automatic_headers = False
    assert client.put(path, json={'title': 'No precondition'}).status_code == 428
    assert client.delete(path).status_code == 428
    assert client.put(path, json={'title': 'Winner'}, headers={'If-Match': '1'}).status_code == 422
    result = client.put(path, json={'title': 'Winner'}, headers={'If-Match': '"1"'})
    assert result.status_code == 200 and result.json()['version'] == 2
    assert client.put(path, json={'title': 'Stale overwrite'}, headers={'If-Match': '"1"'}).status_code == 412
    assert client.delete(path, headers={'If-Match': '"1"'}).status_code == 412
    assert client.get(path).json()['title'] == 'Winner'
    assert len(client.get(path + '/activity').json()['items']) == 2
    assert client.put(path, json={'title': 'Winner'}, headers={'If-Match': '"2"'}).json()['version'] == 2


def test_project_workspace_and_comment_versions(client):
    workspace = f'/api/workspaces/{client.workspace_id}'
    pid = create_project(client)
    project = f'/api/projects/{pid}'
    issue = client.post(project + '/issues', json={'title': 'Notes'}).json()
    comments = project + f"/issues/{issue['id']}/comments"
    comment = client.post(comments, json={'body': 'First'}).json()
    cp = comments + f"/{comment['id']}"
    assert client.get(cp).json()['version'] == 1
    client.automatic_headers = False
    for path, first, second in [(workspace, {'name': 'Renamed'}, {'name': 'Lost rename'}),
                               (project, {'name': 'Changed project'}, {'name': 'Lost project'}),
                               (cp, {'body': 'Edited'}, {'body': 'Lost comment'})]:
        changed = client.put(path, json=first, headers={'If-Match': '"1"'})
        assert changed.status_code == 200 and changed.json()['version'] == 2
        assert client.put(path, json=second, headers={'If-Match': '"1"'}).status_code == 412
    assert client.delete(cp, headers={'If-Match': '"1"'}).status_code == 412
    assert client.delete(project, headers={'If-Match': '"1"'}).status_code == 412


@pytest.mark.parametrize('resource', ['issue', 'comment'])
def test_retried_creates_do_not_duplicate_and_do_not_resurrect_deleted_records(client, db, resource):
    pid = create_project(client)
    path = f'/api/projects/{pid}/issues'
    if resource == 'comment':
        issue = client.post(path, json={'title': 'Discussion'}).json()
        path += f"/{issue['id']}/comments"
    body = {'title': 'One issue'} if resource == 'issue' else {'body': 'One comment'}
    headers = {'Idempotency-Key': uuid4().hex}
    first = client.post(path, json=body, headers=headers)
    replay = client.post(path, json=body, headers=headers)
    assert first.status_code == replay.status_code == 201
    assert first.json()['id'] == replay.json()['id']
    assert len(client.get(path).json()['items']) == 1
    changed_body = {'title': 'Different'} if resource == 'issue' else {'body': 'Different'}
    assert client.post(path, json=changed_body, headers=headers).status_code == 409
    item = path + f"/{first.json()['id']}"
    assert client.delete(item).status_code == 204
    assert client.post(path, json=body, headers=headers).status_code == 410
    assert client.get(path).json()['items'] == []
    assert len(db.scalars(select(CreationRequest)).all()) >= 1


def test_retry_key_validation_expiry_and_cross_resource_scope(client, db):
    pid = create_project(client)
    path = f'/api/projects/{pid}/issues'
    client.automatic_headers = False
    for key in [None, '', 'short', 'x'*81, 'bad key with spaces']:
        headers = {'Idempotency-Key': key} if key is not None else {}
        assert client.post(path, json={'title': 'Invalid'}, headers=headers).status_code == 400
    key = uuid4().hex
    first = client.post(path, json={'title': 'One'}, headers={'Idempotency-Key': key}).json()
    assert client.post(path + f"/{first['id']}/comments", json={'body': 'Wrong scope'}, headers={'Idempotency-Key': key}).status_code == 409
    record = db.scalar(select(CreationRequest))
    assert record.key_hash != key
    record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1); db.commit()
    after = client.post(path, json={'title': 'One'}, headers={'Idempotency-Key': key})
    assert after.status_code == 201 and after.json()['id'] != first['id']


def test_retry_returns_current_record_without_an_extra_history_event(client):
    pid = create_project(client)
    path = f'/api/projects/{pid}/issues'
    key = uuid4().hex
    issue = client.post(path, json={'title': 'Original'}, headers={'Idempotency-Key': key}).json()
    item = path + f"/{issue['id']}"
    client.put(item, json={'title': 'Current'})
    result = client.post(path, json={'title': 'Original'}, headers={'Idempotency-Key': key})
    assert result.json()['title'] == 'Current' and result.json()['version'] == 2
    assert len(client.get(item + '/activity').json()['items']) == 2


def test_creation_failure_does_not_consume_key(client, db, monkeypatch):
    pid = create_project(client)
    from backend.main import record_activity
    def fail(*args, **kwargs):
        args[0].flush()
        raise RuntimeError('Injected failure')
    monkeypatch.setattr('backend.main.record_activity', fail)
    path = f'/api/projects/{pid}/issues'
    headers = {'Idempotency-Key': uuid4().hex}
    with pytest.raises(RuntimeError, match='Injected'):
        client.post(path, json={'title': 'Recover'}, headers=headers)
    assert db.scalar(select(CreationRequest)) is None
    assert client.get(path).json()['items'] == []
    monkeypatch.setattr('backend.main.record_activity', record_activity)
    assert client.post(path, json={'title': 'Recover'}, headers=headers).status_code == 201
