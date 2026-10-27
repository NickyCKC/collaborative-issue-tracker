"""Native PostgreSQL backups; restoration is restricted to an empty test database."""
import argparse
import os
import re
import shutil
import subprocess
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from backend.database import ROOT, database_url


def client(name):
    executable = name + ('.exe' if os.name == 'nt' else '')
    directories = [os.getenv('PG_BIN', ''), str(ROOT / '.local/tools/pg18/bin')]
    for directory in directories:
        if directory and (Path(directory) / executable).is_file():
            return str((Path(directory) / executable).resolve())
    found = shutil.which(executable)
    if not found:
        raise RuntimeError('Install PostgreSQL client tools 18 or set PG_BIN to their bin directory. See docs/operations.md.')
    return found


def environment(url):
    parsed = make_url(url)
    env = dict(os.environ, PGHOST=parsed.host or '127.0.0.1', PGPORT=str(parsed.port or 5432),
        PGUSER=parsed.username or '', PGPASSWORD=parsed.password or '', PGDATABASE=parsed.database or '',
        PGCONNECT_TIMEOUT='10', PGAPPNAME='tracker-backup')
    for parameter, variable in [('sslmode', 'PGSSLMODE'), ('sslrootcert', 'PGSSLROOTCERT'), ('channel_binding', 'PGCHANNELBINDING')]:
        if parameter in parsed.query:
            env[variable] = parsed.query[parameter]
    return env


def dump(url, path):
    path = Path(path).resolve()
    if path.exists():
        raise FileExistsError('Refusing to overwrite an existing backup.')
    path.parent.mkdir(parents=True, exist_ok=True)
    executable = client('pg_dump')
    version = subprocess.run([executable, '--version'], check=True, capture_output=True, text=True).stdout
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            server_major = int(connection.scalar(text('SHOW server_version_num'))) // 10000
        if int(re.search(r'(\d+)\.', version).group(1)) < server_major:
            raise RuntimeError('pg_dump must be at least as new as the database server major version.')
    finally:
        engine.dispose()
    result = subprocess.run([executable, '--format=custom', '--no-owner', '--no-acl', '--file', str(path)],
                            env=environment(url), capture_output=True, timeout=180)
    if result.returncode:
        raise RuntimeError('pg_dump failed; no successful backup is claimed. Inspect the PostgreSQL connection/client configuration.')
    return path


def restore(url, path):
    name = make_url(url).database or ''
    if not name.endswith('_restore_test'):
        raise ValueError('Restore target must be a dedicated database ending in _restore_test.')
    engine = create_engine(url)
    try:
        if inspect(engine).get_table_names(schema='public'):
            raise ValueError('Restore target must be empty. Existing tables will never be overwritten.')
    finally:
        engine.dispose()
    result = subprocess.run([client('pg_restore'), '--exit-on-error', '--single-transaction', '--no-owner', '--no-acl',
        '--dbname', name, str(Path(path).resolve())], env=environment(url), capture_output=True, timeout=180)
    if result.returncode:
        raise RuntimeError('pg_restore failed; no successful restoration is claimed.')


def revoke_restored_access(engine):
    # A backup must not resurrect sessions or already-consumed recovery codes.
    with engine.begin() as connection:
        connection.execute(text('DELETE FROM login_sessions'))
        connection.execute(text('UPDATE users SET recovery_hash = NULL'))
        connection.execute(text('DELETE FROM service_heartbeats'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['backup', 'restore'])
    parser.add_argument('archive', type=Path)
    parser.add_argument('--database', help='Required empty restore database name, ending in _restore_test.')
    args = parser.parse_args()
    url = database_url()
    if args.action == 'backup':
        dump(url, args.archive)
        print('Backup completed. It contains private application data; keep it outside Git and deployment artifacts.')
    else:
        if not args.database:
            parser.error('--database is required for restoration')
        target = make_url(url).set(database=args.database).render_as_string(hide_password=False)
        restore(target, args.archive)
        engine = create_engine(target)
        try:
            revoke_restored_access(engine)
        finally:
            engine.dispose()
        print('Restored into the empty test database. Sessions/recovery codes were revoked. Review credentials before any production cutover.')


if __name__ == '__main__':
    main()
