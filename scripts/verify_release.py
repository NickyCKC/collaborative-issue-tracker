"""Measure a fictional HTTPS workload and verify restart/backup recovery."""
import json
import math
import secrets
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from backend.auth import COOKIE
from backend.discussion import add_comment
from backend.models import Activity, Issue, Notification, NotificationJob
from backend.schemas import CommentInput
from scripts.backup import dump, restore, revoke_restored_access
from scripts.check_support import fingerprints, release_server, scratch_database
from scripts.seed_demo import seed


def main():
    directory = Path('.local/release-verification') / uuid4().hex[:10]
    directory.mkdir(parents=True, exist_ok=True)
    password = secrets.token_urlsafe(20)
    measurements = []
    with scratch_database('workload') as source, scratch_database('restore', migrate=False) as target:
        engine = create_engine(source)
        try:
            demo = seed(engine, password)
            with Session(engine) as session, session.begin():
                session.add_all([Issue(project_id=demo['project_id'], title=f'Generated issue {i}', description='Fictional load fixture.',
                    status=['todo', 'in_progress', 'done'][i % 3], priority=['low', 'medium', 'high'][i % 3]) for i in range(10000)])
            with release_server(source, directory / 'initial', tls=True) as (base, verify):
                with httpx.Client(base_url=base, verify=verify, timeout=20, trust_env=False) as owner:
                    login = owner.post('/api/auth/login', json={'username': demo['owner_username'], 'password': password})
                    assert login.status_code == 200
                    assert 'secure' in login.headers['set-cookie'].lower()
                    assert 'content-security-policy' in login.headers
                    owner.headers['X-CSRF-Token'] = login.json()['csrf_token']
                    cookie = owner.cookies.get(COOKIE)
                    code = owner.post('/api/auth/recovery-code', json={'password': password}).json()['recovery_code']
                    path = f"/api/projects/{demo['project_id']}/issues"
                    key = uuid4().hex
                    first = owner.post(path, json={'title': 'Durable retry fixture'}, headers={'Idempotency-Key': key}).json()
                    def workload(number):
                        rows = []
                        with httpx.Client(base_url=base, verify=verify, timeout=20, cookies={COOKIE: cookie},
                            headers={'X-CSRF-Token': login.json()['csrf_token']}, trust_env=False) as client:
                            for i in range(50):
                                start = time.perf_counter()
                                if i % 8 == 0:
                                    response = client.post(path, json={'title': f'Worker {number} item {i}'}, headers={'Idempotency-Key': uuid4().hex})
                                    kind, expected = 'issue_create', 201
                                elif i % 8 == 1:
                                    response = client.post(f"{path}/{demo['issue_id']}/comments", json={'body': f'Fictional comment {number}/{i}'}, headers={'Idempotency-Key': uuid4().hex})
                                    kind, expected = 'comment_create', 201
                                elif i % 8 == 2:
                                    response = client.get(path, params={'q': 'Generated', 'status': 'in_progress', 'limit': 20})
                                    kind, expected = 'filtered_page', 200
                                else:
                                    response = client.get(path, params={'limit': 20})
                                    kind, expected = 'issue_page', 200
                                rows.append(dict(kind=kind, status=response.status_code, expected=expected,
                                    milliseconds=(time.perf_counter()-start)*1000))
                        return rows
                    with ThreadPoolExecutor(max_workers=4) as pool:
                        measurements = [row for batch in pool.map(workload, range(4)) for row in batch]
                    assert all(row['status'] == row['expected'] for row in measurements)
                    assert owner.get('/api/ready').status_code == 200
                    assert owner.get('/').status_code == 200
                    assert owner.get('/api/docs').status_code == 404
            # A known-good release restarts with the same saved record and key.
            with release_server(source, directory / 'restart', tls=True) as (base, verify):
                with httpx.Client(base_url=base, verify=verify, cookies={COOKIE: cookie}, timeout=15, trust_env=False) as client:
                    me = client.get('/api/auth/me'); assert me.status_code == 200
                    client.headers['X-CSRF-Token'] = me.json()['csrf_token']
                    assert client.post(path, json={'title': 'Durable retry fixture'}, headers={'Idempotency-Key': key}).json()['id'] == first['id']
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        with Session(engine) as session:
                            pending = session.scalar(select(func.count()).select_from(NotificationJob).where(NotificationJob.state == 'pending'))
                        if not pending:
                            break
                        time.sleep(0.1)
                    assert pending == 0
            # A failed release configuration must exit without touching records.
            import os
            bad_env = dict(os.environ, APP_ENV='production', APP_ROLE='web', PUBLIC_ORIGIN='http://invalid', DATABASE_URL=source)
            bad = subprocess.run([sys.executable, '-m', 'scripts.serve'], env=bad_env, capture_output=True, timeout=20)
            assert bad.returncode != 0 and b'Production PUBLIC_ORIGIN' in bad.stderr
            with Session(engine) as session:
                comment = add_comment(demo['project_id'], demo['issue_id'], CommentInput(body='Pending at backup time'),
                    SimpleNamespace(user_id=demo['member_id']), session, idempotency_key=uuid4().hex)
            before = fingerprints(engine)
            archive = dump(source, directory / 'database.dump')
            restore(target, archive)
            restored_engine = create_engine(target)
            try:
                after = fingerprints(restored_engine)
                assert before == after
                revoke_restored_access(restored_engine)
                with release_server(target, directory / 'restored', tls=True) as (base, verify):
                    with httpx.Client(base_url=base, verify=verify, cookies={COOKIE: cookie}, timeout=15, trust_env=False) as client:
                        assert client.get('/api/auth/me').status_code == 401
                        assert client.post('/api/auth/recover', json={'username': demo['owner_username'], 'password': password, 'recovery_code': code}).status_code == 401
                        # This synthetic jar initially injected an old root-path
                        # cookie. Clear it before login sets the real /api cookie.
                        client.cookies.clear()
                        login = client.post('/api/auth/login', json={'username': demo['owner_username'], 'password': password})
                        assert login.status_code == 200
                        client.headers['X-CSRF-Token'] = login.json()['csrf_token']
                        assert client.post(path, json={'title': 'Durable retry fixture'}, headers={'Idempotency-Key': key}).json()['id'] == first['id']
                        assert client.get(f"{path}/{demo['issue_id']}").status_code == 200
                        deadline = time.monotonic() + 10
                        while time.monotonic() < deadline:
                            with Session(restored_engine) as session:
                                event = session.scalar(select(Activity.id).where(Activity.action == 'comment_created', Activity.details['comment_id'].as_integer() == comment['id']))
                                job = session.scalar(select(NotificationJob).where(NotificationJob.activity_id == event))
                                delivered = job is not None and job.state == 'delivered'
                            if delivered:
                                break
                            time.sleep(0.1)
                        assert delivered
                        with Session(restored_engine) as session:
                            assert session.scalar(select(func.count()).select_from(Notification).where(Notification.job_id == job.id)) == 1
                        # Sequence restoration must allow another fresh issue.
                        fresh = client.post(path, json={'title': 'After restore'}, headers={'Idempotency-Key': uuid4().hex})
                        assert fresh.status_code == 201 and fresh.json()['id'] > first['id']
            finally:
                restored_engine.dispose()
        finally:
            engine.dispose()
    def summarize(rows):
        values = sorted(row['milliseconds'] for row in rows)
        return dict(requests=len(values), unexpected_statuses=sum(row['status'] != row['expected'] for row in rows),
            p50_ms=round(statistics.median(values), 2), p95_ms=round(values[math.ceil(len(values)*.95)-1], 2),
            p99_ms=round(values[math.ceil(len(values)*.99)-1], 2), maximum_ms=round(max(values), 2))
    report = dict(recorded_at=datetime.now(timezone.utc).isoformat(), conditions=dict(protocol='Verified local HTTPS with secure cookies and production middleware',
        clients=4, requests_per_client=50, generated_issues=10000, fixture_issues=demo['issues'], percentile_method='nearest-rank',
        worker_poll_seconds=.1, database='Local PostgreSQL; isolated fictional databases; TLS terminates in Uvicorn for this check',
        limits='One machine, warm authenticated sessions and keep-alive connections; not a production capacity or availability guarantee'),
        total=summarize(measurements), cases={kind:summarize([row for row in measurements if row['kind']==kind]) for kind in sorted({row['kind'] for row in measurements})},
        recovery=dict(backup_bytes=archive.stat().st_size, raw_table_and_sequence_fingerprints_match=True,
            verified_tables=sorted(before), old_sessions_and_codes_revoked=True, restart_preserved_session_and_retry_key=True,
            invalid_release_rejected=True, pending_job_delivered_once_after_restore=True, fresh_insert_after_restore=True))
    Path('docs/release-verification.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report['total'], indent=2))
    print('PASS: restart, rejected bad release, backup/restore fingerprints, session/code revocation, pending delivery and sequences.')


if __name__ == '__main__':
    main()
