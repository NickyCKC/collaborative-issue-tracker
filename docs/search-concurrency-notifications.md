# Milestones 9-11 delivery and walkthrough

Implemented October 25, 2026. Stop before milestone 12. The project remains local and its repository private. This checkpoint supersedes the earlier collaboration guide's search/concurrency limitations; earlier evidence remains historical.

## Delivered behavior

Search is a literal case-insensitive title/description substring, combined with status, priority and assignee filters. Pages default to 20 issues, capped at 100 through the API, in descending ID order. The first result includes through_id (the insert ceiling); next_before_id identifies the next older page. Later inserts cannot shift an ongoing browse. Filter/project changes reset navigation; Refresh results includes new arrivals. Edits/deletions can still change current matches. Summary counts cover filtered results, and the board explicitly shows the current page. Comments and activity load older entries in bounded batches too.

Workspace/project/issue/comment reads expose integer version. PUT and applicable DELETE requests require If-Match containing that quoted version. Missing is 428, malformed is 422, stale is 412. The interface keeps rejected drafts; Reload latest record explicitly discards the draft and uses the current version. There is no silent merge. Comment edits have equivalent controls. Versions apply to each record, not the entire issue discussion.

Issue/comment creation requires Idempotency-Key. Within 24 hours, the same user/key/scope/normalized payload returns the same record ID with its current representation; it does not duplicate the record or history. Different payload/scope reuse is 409. Deleted records are 410 while their parent remains accessible, otherwise normal 404 access/deletion rules apply. The browser preserves a key for an unchanged retry and rotates it for changed/new submissions. Closing the page loses unsent drafts and browser-held keys. Other POST routes do not promise retry-key protection. Expired key metadata is replaced on reuse and otherwise awaits operator cleanup.

New assignments and new comments queue in-app notifications in the same transaction as their activity. A separate worker delivers receipts to a private inbox. Self-assignments do not notify oneself; comments notify other current workspace members. Delivery checks membership and whether the triggering assignment/comment still applies. Removal also hides prior inbox entries. There is no historical notification backfill and no email delivery. Owners can inspect Notification delivery and explicitly retry failed jobs. Automatic delivery stops after five failures per batch, with 2/4/8/16-second waits before subsequent attempts. Failures expose sanitized categories rather than provider messages or content.

## Verification evidence

- 129 local PostgreSQL backend tests passed; 34 interface interaction tests passed in jsdom; TypeScript and production build passed. Existing workflow tests use fresh versions/keys through a documented client helper; conflict and retry tests explicitly control stale/missing versions and reused keys.
- Separate committed PostgreSQL connections verify one winner for concurrent stale writes and one creation/history effect for simultaneous matching issue/comment creates.
- The worker crash/restart test is an actual subprocess exit after an uncommitted inbox INSERT, followed by fresh worker processes. The result is one delivered receipt and no duplicate.
- Injected history/enqueue/delivery failures verify rollback boundaries, backoff and retry exhaustion. Controlled test failures do not claim real external provider incidents.
- scripts/http_check.py passes through actual Vite/FastAPI/PostgreSQL and launches a separate worker process: scoped search, creation replay, stale write rejection, assignment/comment delivery, read marking and access removal, plus previous authentication/workspace/issue flows. It cleans only its fictional fixture IDs.
- Query measurements: 15,000 fictional issues, three projects, 30 warm local runs per case. Query-function p95 2.196 ms first page, 2.084 ms combined filters, 4.534 ms substring, 1.668 ms continuation. These exclude HTTP and concurrent load. See [measurements](search-measurements.json) and [decision 009](decisions/009-scoped-search-and-pages.md).
- Schema upgrades through 006 and model drift checks pass. Python dependency validation passes; npm audit reported zero known vulnerabilities at verification time.
- Data comparison against the pre-9 snapshot preserves all 22 application rows across eight tables, plus the two still-retained original sessions. One expired original session was removed by existing sign-in expiry cleanup, not by a schema migration. The snapshot remains local and ignored.
- Milestone 9 hosted check: [40196008912](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40196008912). Milestone 10 hosted check: [40196880847](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40196880847). Milestone 11 hosted check: [40198511008](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40198511008) passed for implementation commit fe92baa858dc8eb27c0f7bec0cd7d018b015fde9: fresh Ubuntu checkout, PostgreSQL 18, migration 001 through 006, no schema drift, dependency checks, 129 backend tests, clean npm install, 34 interface tests and the build.

Live browser visual inspection is unverified; no screenshot or real-browser end-to-end pass is claimed. Starlette's upstream test-client adapter emits its existing deprecation warning. This is a local implementation, with no deployment, production workload, external email, live synchronization or uptime claim. Worker health monitoring, production packaging and deployment remain later milestones.

## Windows startup

Run all commands in PowerShell from the repository root:

```powershell
Set-Location C:\Dev\projects\portfolio\collaborative-issue-tracker
```

Keep the database terminal running (`npm run db`). Stop the old API before upgrading, then in the API terminal run:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Expected: `006 (head)` and Uvicorn listening at port 8000. In the frontend terminal run `npm run dev`, then open http://127.0.0.1:5173/. In a fourth terminal start the worker:

```powershell
.\.venv\Scripts\python.exe -m backend.worker
```

Expected: `Notification worker started; polling every 1 second(s). Press Ctrl+C to stop.` Leave it running. There is no worker URL or extra port. It reads PostgreSQL directly. Keep all services local. Stop each process with Ctrl+C; committed jobs and records remain. Do not launch duplicate copies of services already running.

For bounded operator checks, `python -m backend.worker --once` processes at most one due job and prints a processed boolean. `--drain` handles currently due work and exits without waiting for future retries. Use the virtual environment executable as above. The worker process is needed for notifications; the API alone still saves pending jobs.

## Verification commands

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pip check
npm run test:ui
npm run build
npm audit
.\.venv\Scripts\python.exe -m scripts.http_check
```

Expected: passing tests, no schema drift, valid Python dependencies, successful frontend build, audit report and an HTTP PASS line. The HTTP command needs the API and Vite running. The dedicated _test database isolates automated tests from saved application data.

To reproduce query measurements, run `python -m scripts.measure_search` with the virtual environment; it requires the dedicated _test database, inserts only fictional rows inside a rolled-back transaction, and writes aggregate timings/plan summaries to docs/search-measurements.json. Timing changes with the machine, cache and schema; the recorded measurements describe the milestone-9 checkpoint.

## Walkthrough after delivery

1. Sign in with two fictional accounts in normal/Incognito Chrome and invite both into one workspace. As Owner, create a project and enough issues to exercise Next page, or use a small project for filters first. Search title/description, combine status/priority/assignee filters and switch list/board. Reset filters to see all matching issues. The board labels its current-page boundary.
2. Open the same issue in both accounts. Save a change in one, then submit a different change in the other. Expect a conflict with the second draft still visible. Copy desired text before choosing Reload latest record (discard draft); edit the latest version and save again. A stale delete is rejected too.
3. Assign an issue to the other account. With the worker running, open Notifications there and refresh. Open the notification's issue and mark the notification read. Add a comment as one account; the other receives a comment notification. No self-notification is expected.
4. As Owner, open Notification delivery. Inspect pending/delivered counts, filter states, and review attempt counts. A failed job can be retried explicitly; automated tests exercise exhaustion rather than exposing a failure-injection switch in the app.
5. To see recovery, stop the worker, create a new assignment/comment, and observe a pending job. Start the worker again and refresh the recipient inbox; the pending job should deliver. If that event became obsolete meanwhile, it is cancelled with an explanation.
6. Remove the Member and refresh their inbox. Workspace notifications disappear. Discuss why both delivery and later reads recheck membership.
7. Stop here before discussing milestone-12 hosting and configuration choices.
