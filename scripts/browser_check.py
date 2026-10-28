"""Run Chromium/axe checks against a built UI and a fresh fictional database."""
import json
import os
import secrets
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine

from backend.database import ROOT
from scripts.check_support import release_server, scratch_database
from scripts.seed_demo import seed


def main():
    directory = ROOT / '.local/browser-check'
    directory.mkdir(parents=True, exist_ok=True)
    password = secrets.token_urlsafe(20)
    with scratch_database('browser') as url:
        engine = create_engine(url)
        try:
            demo = seed(engine, password)
        finally:
            engine.dispose()
        with release_server(url, directory / 'server') as (base, _):
            env = dict(os.environ, E2E_BASE_URL=base, E2E_PASSWORD=password,
                E2E_DEMO=json.dumps(demo), E2E_ARTIFACTS=str(directory))
            if os.name == 'nt':
                env.setdefault('PLAYWRIGHT_CHANNEL', 'chrome')
            result = subprocess.run([shutil.which('node'), str(ROOT / 'node_modules/@playwright/test/cli.js'), 'test',
                '--config', str(ROOT / 'frontend/playwright.config.ts')], cwd=ROOT, env=env, timeout=300)
            if result.returncode:
                raise SystemExit(result.returncode)
    report = json.loads((directory / 'results.json').read_text(encoding='utf-8'))
    channel = env.get('PLAYWRIGHT_CHANNEL') or 'bundled Chromium'
    evidence = dict(recorded_at=datetime.now(timezone.utc).isoformat(), browser=f'Playwright: {channel} on {sys.platform}',
        frontend='Compiled production assets; isolated local HTTP development-cookie profile',
        counts=report['stats'], checks=['registration/recovery', 'pagination/filters/board', 'competing edits',
            'comments/notifications/delivery', 'WCAG 2 A/AA and 2.1 AA axe checks', 'responsive overflow', 'keyboard dialog focus'],
        screenshots=['desktop.png', 'mobile.png', 'mobile-board.png', 'mobile-filters.png', 'mobile-list-row.png', 'desktop-board-card.png'],
        limits='Automated checks and reviewed screenshots do not establish complete accessibility conformance. Public HTTPS deployment is a separate gate.')
    Path('docs/browser-verification.json').write_text(json.dumps(evidence, indent=2)+'\n', encoding='utf-8')
    print('PASS: real-browser flows, axe checks, desktop/mobile layout and keyboard focus.')


if __name__ == '__main__':
    main()
