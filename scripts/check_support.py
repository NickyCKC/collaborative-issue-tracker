"""Isolated verification helpers. Never replace an existing application database."""
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import httpx
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from backend.database import ROOT, database_url
from scripts.serve import stop_child


@contextmanager
def scratch_database(label, migrate=True):
    if label not in {'browser', 'workload', 'restore', 'clean'}:
        raise ValueError('Unknown verification database purpose.')
    base = make_url(database_url(test=True))
    if not (base.database or '').endswith('_test') or base.host not in {'127.0.0.1', 'localhost'}:
        raise ValueError('Verification requires an explicit local PostgreSQL _test connection.')
    name = f'tracker_{secrets.token_hex(5)}_{label}_test'
    assert re.fullmatch(r'tracker_[a-f0-9]{10}_[a-z]+_test', name)
    admin = create_engine(base.set(database='postgres'), isolation_level='AUTOCOMMIT')
    created = False
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"')); created = True
        url = base.set(database=name).render_as_string(hide_password=False)
        if migrate:
            config = Config(str(ROOT / 'alembic.ini'))
            config.set_main_option('script_location', str(ROOT / 'migrations'))
            config.set_main_option('sqlalchemy.url', url.replace('%', '%%'))
            command.upgrade(config, 'head')
        yield url
    finally:
        if created:
            with admin.connect() as connection:
                connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def test_certificate(directory):
    directory.mkdir(parents=True, exist_ok=True)
    executable = shutil.which('openssl') or ('C:/Program Files/Git/usr/bin/openssl.exe' if os.name == 'nt' else None)
    if not executable or not Path(executable).is_file():
        raise RuntimeError('OpenSSL is required for the isolated local HTTPS check.')
    cert, key = directory / 'certificate.pem', directory / 'private-key.pem'
    subprocess.run([executable, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2',
        '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1', '-out', str(cert), '-keyout', str(key)],
        check=True, capture_output=True, timeout=20)
    return cert, key


@contextmanager
def release_server(url, directory, tls=False, port=None):
    directory.mkdir(parents=True, exist_ok=True)
    port = port or free_port()
    base = f'{"https" if tls else "http"}://127.0.0.1:{port}'
    env = dict(os.environ, APP_ENV='production' if tls else 'development', APP_ROLE='web', DATABASE_URL=url,
        PORT=str(port), APP_BIND='127.0.0.1', PUBLIC_ORIGIN=base, APP_ORIGINS=base,
        AUTH_RATE_SECRET=secrets.token_hex(32), COOKIE_SECURE='true' if tls else 'false')
    verify = True
    if tls:
        cert, key = test_certificate(directory)
        env.update(TLS_CERT_FILE=str(cert), TLS_KEY_FILE=str(key))
        verify = ssl.create_default_context(cafile=str(cert))
    else:
        env.pop('TLS_CERT_FILE', None); env.pop('TLS_KEY_FILE', None)
    with (directory / 'server.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable, '-m', 'scripts.serve', '--with-worker', '--migrate', '--worker-poll-seconds', '0.1'],
            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        try:
            with httpx.Client(base_url=base, verify=verify, timeout=3, trust_env=False) as client:
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise RuntimeError('Release process exited. Inspect its ignored verification log.')
                    try:
                        if client.get('/api/ready').status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.2)
                else:
                    raise RuntimeError('Release readiness timed out. Inspect its ignored verification log.')
            yield base, verify
        finally:
            stop_child(process)


def fingerprints(engine):
    def encode(value):
        return value.astimezone(timezone.utc).isoformat() if isinstance(value, datetime) else str(value)
    result = {}
    with engine.connect() as connection:
        for table in inspect(engine).get_table_names(schema='public'):
            quoted = engine.dialect.identifier_preparer.quote(table)
            rows = connection.execute(text(f'SELECT * FROM public.{quoted}')).mappings().all()
            values = sorted(json.dumps(dict(row), sort_keys=True, default=encode) for row in rows)
            result[table] = dict(rows=len(rows), sha256=sha256('\n'.join(values).encode()).hexdigest())
        sequences = connection.execute(text("SELECT sequencename,last_value FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename")).all()
        result['sequences'] = dict(rows=len(sequences), sha256=sha256(json.dumps([list(row) for row in sequences]).encode()).hexdigest())
    return result
