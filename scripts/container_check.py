"""Verify the actual non-root release image on a local Docker host (CI/Linux)."""
import argparse
import json
import os
import secrets
import ssl
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import httpx

from backend.database import ROOT
from scripts.check_support import free_port, scratch_database, test_certificate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', default='tracker:check')
    args = parser.parse_args()
    directory = ROOT / '.local/container-check'
    cert, key = test_certificate(directory)
    directory.chmod(0o755); cert.chmod(0o444); key.chmod(0o444)
    port, name = free_port(), 'tracker-check-' + uuid4().hex[:10]
    base = f'https://127.0.0.1:{port}'
    verify = ssl.create_default_context(cafile=str(cert))
    password = secrets.token_urlsafe(20)
    with scratch_database('clean', migrate=False) as url:
        variables = dict(DATABASE_URL=url, APP_ENV='production', APP_ROLE='web', APP_BIND='127.0.0.1',
            AUTH_RATE_SECRET=secrets.token_hex(32), PUBLIC_ORIGIN=base, PORT=str(port),
            TLS_CERT_FILE='/tls/certificate.pem', TLS_KEY_FILE='/tls/private-key.pem')
        command = ['docker', 'run', '--rm', '--name', name, '--network', 'host', '--volume', f'{directory}:/tls:ro']
        for variable in variables:
            command.extend(['--env', variable])
        command.append(args.image)
        with (directory / 'container.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen(command, env=dict(os.environ, **variables), stdout=log, stderr=subprocess.STDOUT)
            try:
                with httpx.Client(base_url=base, verify=verify, timeout=5, trust_env=False) as owner, httpx.Client(base_url=base, verify=verify, timeout=5, trust_env=False) as member:
                    deadline = time.monotonic() + 90
                    while time.monotonic() < deadline:
                        if process.poll() is not None:
                            raise RuntimeError('Container exited; inspect the ignored container log.')
                        try:
                            if owner.get('/api/ready').status_code == 200:
                                break
                        except httpx.HTTPError:
                            pass
                        time.sleep(.25)
                    else:
                        raise RuntimeError('Container readiness timed out.')
                    uid = subprocess.run(['docker', 'exec', name, 'id', '-u'], capture_output=True, text=True, check=True).stdout.strip()
                    assert uid == '10001'
                    root = owner.get('/'); assert root.status_code == 200 and 'src="/assets/' in root.text
                    assert "default-src 'self'" in root.headers['content-security-policy']
                    assert owner.get('/api/docs').status_code == 404
                    users = []
                    for client, role in [(owner, 'owner'), (member, 'member')]:
                        result = client.post('/api/auth/register', json={'username': 'image_' + role + '_' + uuid4().hex[:8], 'password': password})
                        assert result.status_code == 201 and 'secure' in result.headers['set-cookie'].lower()
                        client.headers['X-CSRF-Token'] = result.json()['csrf_token']
                        users.append(result.json()['user'])
                    workspace = owner.post('/api/workspaces', json={'name': 'Container verification'}).json()
                    code = owner.post(f"/api/workspaces/{workspace['id']}/invitations", json={'username': users[1]['username']}).json()['token']
                    assert member.post('/api/invitations/accept', json={'token': code}).status_code == 200
                    project = owner.post(f"/api/workspaces/{workspace['id']}/projects", json={'name': 'Image check'}).json()
                    issue = owner.post(f"/api/projects/{project['id']}/issues", json={'title': 'Verify the packaged worker', 'assignee_id': users[1]['id']}, headers={'Idempotency-Key': uuid4().hex}).json()
                    deadline = time.monotonic() + 35
                    while time.monotonic() < deadline:
                        notifications = member.get('/api/notifications').json()['items']
                        if any(item['issue_id'] == issue['id'] for item in notifications):
                            break
                        time.sleep(.3)
                    else:
                        raise RuntimeError('The packaged worker did not deliver its job.')
                report = dict(image=args.image, uid=uid, fresh_migrations=True, compiled_frontend_served=True,
                    verified_local_https=True, secure_cookies=True, csrf_workspace_invitation_flow=True,
                    separate_packaged_worker_delivered=True, limits='CI host network and a test CA; not a public cloud deployment.')
                (directory / 'summary.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
                print('PASS: actual release image, non-root user, fresh migrations, HTTPS, accounts, invitations and worker delivery.')
            finally:
                subprocess.run(['docker', 'rm', '--force', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                process.wait(timeout=15)


if __name__ == '__main__':
    main()
