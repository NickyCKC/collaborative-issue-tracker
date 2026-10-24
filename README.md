# Collaborative Issue Tracker

A focused application for organizing projects and issues. Built with React, TypeScript, FastAPI, and PostgreSQL.

**Current stage:** milestones **1–3 complete**. This is a local, single-workspace application. Accounts, invitations, permissions, comments, assignment, notifications, and deployment are planned, not implemented. Local verification passed 22 API tests and 8 interface tests; hosted GitHub checks also passed. Live browser visual QA remains unverified. See [MILESTONES.md](MILESTONES.md) for the full checklist, [verification](docs/verification.md) for evidence, and [design](docs/design.md) for the application rules.

## What works

- Create, view, edit, and delete projects.
- Create, view, edit, and delete issues within a project.
- Edit issue descriptions, status (To do / In progress / Done), and priority (Low / Medium / High).
- Persist records in PostgreSQL across application restarts.
- Reject blank/oversized fields, invalid status/priority values, and unknown request fields.
- Prevent project deletion while issues remain; the database enforces the relationship.
- Show loading, empty, retry, and save-error states. Failed saves preserve entered text.
- Display UTC-backed timestamps in the viewer's local time.

There is **no authentication yet**. Keep all services bound to `127.0.0.1`; do not publish this stage. The repository is private.

## Windows setup

Use Python 3.13 and Node.js 22.14 or newer in the Node 22 line (or a supported newer LTS). The recorded environment and verification limits are in [verification.md](docs/verification.md). Run every command below in **PowerShell**, from the repository root:

```powershell
Set-Location C:\Dev\projects\portfolio\collaborative-issue-tracker
```

On another computer, substitute your checkout location. Activation is optional; commands call the virtual environment's Python directly.

### 1. Install dependencies once

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
```

Expected: Python dependencies install successfully and npm finishes without dependency errors. `package-lock.json` records the JavaScript dependency versions. If npm 11.2 reports an `edgesOut` error, use the newer npm without changing your system installation:

```powershell
npx --yes npm@11.21.1 ci
```

The `embedded-postgres` development dependency supplies real PostgreSQL binaries for your platform. No Docker installation or Windows database service is required. Its package version has a `beta` suffix; this development convenience is not a production database deployment. On npm versions that block install scripts, review and allow the PostgreSQL package's documented post-install script before starting the database. An external PostgreSQL server is also supported below.

### 2. Start the database (terminal A)

```powershell
npm run db
```

Expected: `PostgreSQL ready at 127.0.0.1:55432`. Leave this terminal open. It creates `issue_tracker` and a separate `issue_tracker_test` database, with a generated local password in ignored `.local/database.json`. Database files remain in ignored `.local/postgres/`. Restarting this command retains the data. Do not run a second copy or delete `.local` to fix a startup problem; that directory contains your data.

### 3. Create the tables and start the API (terminal B)

A **migration** is a versioned database change. Apply migrations before starting the backend:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Expected: migration version `001 (head)`, followed by Uvicorn listening on `http://127.0.0.1:8000`. Leave the terminal open. Repeating `upgrade head` is safe; it does not recreate your data.

### 4. Start the interface (terminal C)

```powershell
npm run dev
```

Open **http://127.0.0.1:5173/**. Expected: the Development workspace and a button to create the first project. The frontend sends `/api` requests through Vite to the backend; no cross-origin configuration is needed.

Create a project, create an issue, edit its status/priority, and reload the page. Records should remain. Issue deletion asks for confirmation. To delete a project, delete its issues first. Use fictional demonstration data only.

Interactive API documentation: **http://127.0.0.1:8000/api/docs**. Health check: **http://127.0.0.1:8000/api/health**.

Stop the frontend and API with `Ctrl+C`, then stop the database the same way. This preserves records for the next session.

## Checks

Keep PostgreSQL running. From the root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pip check
npm run test:ui
npm run build
npm audit
```

Expected: API tests and interface tests pass, Alembic reports `No new upgrade operations detected`, Python reports no broken requirements, the TypeScript/build check exits successfully, and npm prints its dependency audit. Record actual results rather than assuming a clean audit will persist forever.

The API tests use PostgreSQL, not SQLite. They apply migrations to a dedicated database ending in `_test` and roll back test changes. Do not run parallel test suites against the same test database. Interface tests simulate browser interactions with jsdom; they do not replace live browser QA.

With the API and frontend running, this additional check exercises the actual HTTP path and cleans up only its own temporary records:

```powershell
.\.venv\Scripts\python.exe scripts\http_check.py
```

## External PostgreSQL (optional)

Instead of the local runner, create empty development and test databases on your own PostgreSQL server. Set these in each relevant terminal, replacing placeholders with your own connection details:

```powershell
$env:DATABASE_URL = 'postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/issue_tracker'
$env:TEST_DATABASE_URL = 'postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/issue_tracker_test'
```

Then follow the migration/API/check steps above. `.env.example` documents these variables; `.env` files are not automatically loaded. Keep credentials out of Git and screenshots. Hosted checks supply their own database through environment variables.

## Structure

```text
backend/              API endpoints, validation, database connection, tables
frontend/src/         React interface, API helper, forms, interface tests
migrations/           Explicit versioned database schema
tests/                PostgreSQL-backed API and constraint tests
scripts/              Local database runner and HTTP verification
docs/                 Design, decisions, and observed verification
MILESTONES.md         Full roadmap and completion evidence
```

See [third-party notices](THIRD_PARTY_NOTICES.md) for dependency attribution. Source is original application code; no external issue-tracker template or tutorial implementation was copied.
