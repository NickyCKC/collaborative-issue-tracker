"""Run a built release, optionally supervising its separate notification worker."""
import argparse
import os
import signal
import subprocess
import sys
import time

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from backend.database import ROOT, database_url
from backend.settings import settings


def migrate():
    print('Applying database migrations...', flush=True)
    engine = create_engine(database_url(), connect_args={'connect_timeout': 5})
    config = Config(str(ROOT / 'alembic.ini'))
    config.set_main_option('script_location', str(ROOT / 'migrations'))
    config.set_main_option('sqlalchemy.url', database_url().replace('%', '%%'))
    try:
        with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as connection:
            connection.execute(text('SET statement_timeout = 60000'))
            connection.execute(text('SELECT pg_advisory_lock(74012014)'))
            try:
                command.upgrade(config, 'head')
            finally:
                connection.execute(text('SELECT pg_advisory_unlock(74012014)'))
    except SQLAlchemyError:
        raise SystemExit('Database migration failed; this release will not accept traffic.') from None
    finally:
        engine.dispose()
    print('Database schema is ready.', flush=True)


def stop_child(child):
    if child.poll() is not None:
        return
    if os.name == 'nt':
        # Windows virtual-environment launchers have their own child interpreter.
        subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        child.terminate()
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        child.kill(); child.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-worker', action='store_true')
    parser.add_argument('--migrate', action='store_true')
    parser.add_argument('--worker-poll-seconds', type=float, default=15)
    args = parser.parse_args()
    if not (ROOT / 'frontend' / 'dist' / 'index.html').is_file():
        raise SystemExit('Build the frontend with npm run build before serving a release.')
    port = int(os.getenv('PORT', '8000'))
    if not 1 <= port <= 65535 or not 0.1 <= args.worker_poll_seconds <= 60:
        raise SystemExit('Invalid port or worker polling interval.')
    if args.migrate:
        migrate()
    stopping = False
    def shutdown(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    children = []
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    try:
        if args.with_worker:
            env = dict(os.environ, APP_ROLE='worker')
            children.append(subprocess.Popen([sys.executable, '-m', 'backend.worker', '--poll-seconds', str(args.worker_poll_seconds)], cwd=ROOT, env=env, creationflags=flags, stdout=sys.stdout, stderr=sys.stderr))
        api_command = [sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', os.getenv('APP_BIND', '127.0.0.1'),
            '--port', str(port), '--no-access-log', '--no-proxy-headers', '--limit-concurrency', '32']
        if os.getenv('TLS_CERT_FILE') and os.getenv('TLS_KEY_FILE'):
            api_command.extend(['--ssl-certfile', os.environ['TLS_CERT_FILE'], '--ssl-keyfile', os.environ['TLS_KEY_FILE']])
        children.append(subprocess.Popen(api_command, cwd=ROOT, creationflags=flags, stdout=sys.stdout, stderr=sys.stderr))
        while not stopping:
            if any(child.poll() is not None for child in children):
                raise SystemExit('A release process stopped; the release supervisor is stopping.')
            time.sleep(0.2)
    finally:
        for child in reversed(children):
            stop_child(child)


if __name__ == '__main__':
    main()
