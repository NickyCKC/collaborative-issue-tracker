# Collaborative Issue Tracker

A focused application for organizing projects and issues. Built with React, TypeScript, FastAPI, and PostgreSQL.

**Current stage:** milestones **1-11 complete**, with release preparation, reliability verification and browser polish implemented for milestones 12-14. Local checks pass **143 backend tests, 34 interface tests and five real-browser workflows**. Public hosting remains pending, must stay free, and is not required for local use. See [operations and remaining deployment gates](docs/operations.md), [architecture and demo walkthrough](docs/architecture.md), and the [milestone checklist](MILESTONES.md). Updated clean-checkout/container checks must pass before release packaging is considered verified.

## What works

- Register, sign in, sign out, and resume an unexpired server-stored session.
- Create and switch private workspaces; see the member directory and your role.
- Owners rename workspaces and manage projects; Members manage issues within their workspace.
- Reject unauthenticated, expired-session, cross-workspace, and unauthorized Owner-only requests.
- Create, view, edit, and delete projects.
- Create, view, edit, and delete issues within a project.
- Edit issue descriptions, status (To do / In progress / Done), and priority (Low / Medium / High).
- Issue username-bound invitations that expire after 48 hours, accept them once, or revoke them.
- Promote/demote members and remove access while retaining at least one owner.
- Assign issues to current members; removal clears their assignments.
- Switch between an issue list and three status columns; move cards with explicit controls.
- Add plain-text comments; edit/delete your own comments.
- Read issue changes and comment events; project history retains deleted-issue events.
- Search title/description and combine status, priority and assignee filters with stable ID pages.
- Reject stale edits/deletes using record versions; keep failed drafts until explicit reload.
- Prevent duplicate issue/comment creation for matching retry keys within 24 hours.
- Queue assignment/comment notifications transactionally and deliver them in a separate worker.
- Read a private notification inbox; Owners inspect delivery states and retry failed jobs.
- Persist records in PostgreSQL across application restarts.
- Reject blank/oversized fields, invalid status/priority values, and unknown request fields.
- Prevent project deletion while issues remain; the database enforces the relationship.
- Show loading, empty, retry, and save-error states. Failed saves preserve entered text.
- Display UTC-backed timestamps in the viewer's local time.

Registration now provides a one-use recovery code; save it privately. Existing accounts can generate a code after confirming their password. Recovery revokes older sessions and replaces the code. Production authentication limits, secure configuration, request limits and monitoring are implemented. Keep development services bound to `127.0.0.1`; public exposure still requires the hosting checks in [operations](docs/operations.md). The repository remains private.

## Windows setup

Use Python 3.13 and Node.js 22.14 or newer in the Node 22 line (or a supported newer LTS). The recorded environment and verification limits are in [verification.md](docs/verification.md). Run every command below in **PowerShell**, from the repository root:

```powershell
Set-Location C:\Dev\projects\portfolio\collaborative-issue-tracker
```

On another computer, substitute your checkout location. Activation is optional; commands call the virtual environment's Python directly.

### 1. Install or update dependencies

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

Expected: migration version `007 (head)`, followed by Uvicorn listening on `http://127.0.0.1:8000`. Leave the terminal open. Repeating `upgrade head` is safe; it does not recreate your data. Stop the old API before applying new migrations and restart it afterward. Migration 003 marks earlier issues as imported; 004 adds the search index, 005 adds versions/retry metadata, 006 adds notification tables, and 007 adds recovery codes, authentication counters and worker heartbeats. Existing application rows are retained.

### 4. Start the interface (terminal C)

```powershell
npm run dev
```

Open **http://127.0.0.1:5173/**. Expected: a sign-in screen. Choose **Create an account**, register a username and unique local password, then create your first workspace and project. The frontend sends `/api` requests through Vite to the backend; no cross-origin configuration is needed.

Create a project and issue, edit its status/priority, and reload. Your session and records should remain. Issue deletion asks for confirmation; projects must be empty before deletion. Use fictional demonstration data only. Existing milestone-3 data is retained in the unclaimed legacy workspace and is never automatically granted to the first registrant; [explicit local recovery instructions](docs/accounts-and-workspaces.md#existing-milestone-3-data) explain how to claim it.

### 5. Start background notifications (terminal D)

```powershell
.\.venv\Scripts\python.exe -m backend.worker
```

Expected: `Notification worker started; polling every 1 second(s). Press Ctrl+C to stop.` Leave it running. It needs no URL or additional port. Without it, requests still save notification jobs, which remain pending until the worker starts. New assignments notify the assignee (except self-assignment); new comments notify other current workspace members. This is an in-app inbox, with no email sender. Use Notifications to read it and, as an Owner, Notification delivery to inspect failures/retries. More details: [worker guide](docs/search-concurrency-notifications.md).

Interactive API documentation: **http://127.0.0.1:8000/api/docs**. Health check: **http://127.0.0.1:8000/api/health**.

In `/api/docs`, first register or sign in, then call `/api/auth/me` to obtain the session's `csrf_token`. Enter it in the `X-CSRF-Token` field for writes. The browser cookie identifies the session. For edits/deletes, first GET the record and supply its quoted version in If-Match. Issue/comment creation also requires a fresh Idempotency-Key (a UUID works); reuse that key only when retrying the same action. These operations affect real local records, not a separate sandbox.

Stop the frontend, API and worker with `Ctrl+C`, then stop the database the same way. This preserves records for the next session.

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
.\.venv\Scripts\python.exe -m scripts.http_check
```

## External PostgreSQL (optional)

Instead of the local runner, create empty development and test databases on your own PostgreSQL server. Set these in each relevant terminal, replacing placeholders with your own connection details:

```powershell
$env:DATABASE_URL = 'postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/issue_tracker'
$env:TEST_DATABASE_URL = 'postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/issue_tracker_test'
```

Then follow the migration/API/check steps above. `.env.example` documents these variables; `.env` files are not automatically loaded. Keep credentials out of Git and screenshots. Hosted checks supply their own database through environment variables. Keep the HTTP verification script's database settings pointed at the same local development database as the API; it uses operator access only to provision/remove its own fictional test records.

## Structure

```text
backend/              Accounts/sessions, scoped API, validation, database tables
frontend/src/         React interface, API helper, forms, interface tests
migrations/           Explicit versioned database schema
tests/                PostgreSQL-backed API and constraint tests
scripts/              Local database, operator recovery/demo tools, HTTP checks
docs/                 Design, decisions, and observed verification
MILESTONES.md         Full roadmap and completion evidence
```

See [third-party notices](THIRD_PARTY_NOTICES.md) for dependency attribution. Source is original application code; no external issue-tracker template or tutorial implementation was copied.
