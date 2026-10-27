"""Small, explicit configuration; production must fail closed on missing settings."""
import os
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    production: bool
    origin: str
    cookie_secure: bool
    rate_secret: str
    allowed_hosts: tuple[str, ...]


def load_settings():
    mode = os.getenv('APP_ENV', 'development')
    if mode not in {'development', 'production'}:
        raise RuntimeError('APP_ENV must be development or production.')
    production = mode == 'production'
    role = os.getenv('APP_ROLE', 'web')
    if role not in {'web', 'worker', 'operations'}:
        raise RuntimeError('APP_ROLE must be web, worker or operations.')
    origin = (os.getenv('PUBLIC_ORIGIN') or os.getenv('RENDER_EXTERNAL_URL') or '').rstrip('/')
    secret = os.getenv('AUTH_RATE_SECRET', '')
    secure = os.getenv('COOKIE_SECURE', 'true' if production else 'false').lower() == 'true'
    if production:
        parsed = urlsplit(origin)
        if role == 'web' and (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
            raise RuntimeError('Production PUBLIC_ORIGIN must be one HTTPS origin without a path or credentials.')
        if not secure:
            raise RuntimeError('Production requires secure cookies.')
        if role == 'web' and len(secret) < 32:
            raise RuntimeError('Production requires AUTH_RATE_SECRET with at least 32 characters.')
        if not os.getenv('DATABASE_URL'):
            raise RuntimeError('Production requires an explicit PostgreSQL DATABASE_URL.')
        hosts = tuple(host for host in (parsed.hostname, '127.0.0.1', 'localhost') if host)
    else:
        hosts = ('127.0.0.1', 'localhost', 'testserver')
    return Settings(production, origin, secure, secret or 'local-development-rate-secret', hosts)


settings = load_settings()
