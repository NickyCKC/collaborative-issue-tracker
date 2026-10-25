import pytest
from sqlalchemy import select

from backend.models import Issue, Project
from tests.test_api import create_project


def test_combined_literal_search_and_scoped_counts(client, db):
    pid = create_project(client)
    other = create_project(client, 'Different project')
    uid = client.get('/api/auth/me').json()['user']['id']
    db.add_all([
        Issue(project_id=pid, title='CHECKOUT 50%_done', description='Retry flow', status='done', priority='high', assignee_id=uid),
        Issue(project_id=pid, title='Checkout other', status='todo', priority='low'),
        Issue(project_id=other, title='Checkout 50%_done', status='done', priority='high', assignee_id=uid),
    ]); db.commit()
    path = f'/api/projects/{pid}/issues'
    page = client.get(path, params={'q': '50%_', 'status': 'done', 'priority': 'high', 'assignee_id': uid}).json()
    assert page['total'] == page['done'] == 1
    assert page['in_progress'] == 0
    assert len(page['items']) == 1 and page['items'][0]['project_id'] == pid
    assert client.get(path, params={'q': '  retry  '}).json()['total'] == 1
    assert client.get(path, params={'q': 'checkout'}).json()['total'] == 2
    assert client.get(path, params={'unassigned': True}).json()['total'] == 1
    assert client.get(path, params={'q': "' OR 1=1 --"}).json()['items'] == []
    assert client.get(path, params={'q': 'does not exist'}).json()['total'] == 0


def test_cursor_pages_stay_stable_across_insert_and_delete(client, db):
    pid = create_project(client)
    db.add_all([Issue(project_id=pid, title=f'Issue {number}') for number in range(7)]); db.commit()
    expected = list(db.scalars(select(Issue.id).where(Issue.project_id == pid).order_by(Issue.id.desc())))
    path = f'/api/projects/{pid}/issues'
    first = client.get(path, params={'limit': 3}).json()
    assert [item['id'] for item in first['items']] == expected[:3]
    newer = client.post(path, json={'title': 'New arrival'}).json()
    # Delete an already-consumed row: offset pagination could now skip a row.
    assert client.delete(path + f'/{expected[0]}').status_code == 204
    seen = [item['id'] for item in first['items']]
    cursor = first['next_before_id']
    while cursor:
        page = client.get(path, params={'limit': 3, 'before_id': cursor, 'through_id': first['through_id']}).json()
        seen.extend(item['id'] for item in page['items'])
        cursor = page['next_before_id']
    assert seen == expected
    assert len(seen) == len(set(seen))
    assert newer['id'] not in seen
    assert client.get(path).json()['items'][0]['id'] == newer['id']


@pytest.mark.parametrize('params', [
    {'limit': 0}, {'limit': 101}, {'status': 'invalid'}, {'priority': 'urgent'},
    {'assignee_id': 0}, {'assignee_id': 1, 'unassigned': True}, {'before_id': 3},
    {'through_id': -1}, {'q': 'x'*201}, {'unexpected': 1},
])
def test_invalid_queries(client, params):
    pid = create_project(client)
    assert client.get(f'/api/projects/{pid}/issues', params=params).status_code == 422


def test_bounded_comments_and_history_do_not_repeat(client):
    pid = create_project(client)
    issue = client.post(f'/api/projects/{pid}/issues', json={'title': 'Discussion'}).json()
    path = f"/api/projects/{pid}/issues/{issue['id']}"
    for number in range(5):
        assert client.post(path + '/comments', json={'body': f'Comment {number}'}).status_code == 201
    for suffix in ['/comments', '/activity']:
        first = client.get(path + suffix, params={'limit': 2}).json()
        second = client.get(path + suffix, params={'limit': 2, 'before_id': first['next_before_id']}).json()
        assert len(first['items']) == len(second['items']) == 2
        assert {row['id'] for row in first['items']}.isdisjoint(row['id'] for row in second['items'])
        assert client.get(path + suffix, params={'limit': 101}).status_code == 422
