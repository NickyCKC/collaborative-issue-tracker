# Collaborative Issue Tracker interview guide

Use the short pitch to open, then walk through an issue assignment from the browser to the recipient’s inbox. The strongest follow-ups are how the application enforces workspace boundaries, handles two people editing the same issue, and keeps notifications recoverable.

## 60-second pitch

> I built a full-stack issue tracker for small teams. Users organize work into private workspaces and projects, assign issues, move them through a status board, and discuss changes in comments. I used React and TypeScript for the interface, FastAPI for the API, and PostgreSQL for data and transactions. One design goal was to keep the app predictable when people work at the same time. The API checks current workspace membership, rejects stale edits, and prevents duplicate issue or comment creation when the same request is retried. It also saves activity and notification jobs with the underlying change, so a separate worker can deliver notifications after a restart. I verified the workflows with real PostgreSQL tests, browser tests, and a backup and restore drill.

Milestones 1–11 and 13–14 are complete. Milestone 12’s release packaging and security checks are verified in local and CI environments. Public hosting was deferred, so the application runs locally and the GitHub repository remains private. [Milestones](../MILESTONES.md) · [Operations](operations.md)

## Architecture and code map

```mermaid
flowchart LR
    B[React and TypeScript browser UI] -->|JSON over /api| A[FastAPI application]
    A -->|SQLAlchemy transactions| D[(PostgreSQL)]
    W[Python notification worker] -->|Claim jobs and write inbox entries| D
```

Vite serves the development UI and proxies `/api` to FastAPI. In a built release, FastAPI serves the compiled UI and API from the same origin, meaning the same scheme, host, and port. The worker runs as a separate process with no public port. Alembic applies versioned database schema changes. [Architecture and demo](architecture.md) · [Migration scripts](../migrations/versions/)

| Start here | What to look for |
| --- | --- |
| [App.tsx](../frontend/src/App.tsx), [Tracker.tsx](../frontend/src/Tracker.tsx), [api.ts](../frontend/src/api.ts) | Session restoration, workspace and issue state, and request headers. The list and board render the same page of issue records. |
| [main.py](../backend/main.py), [schemas.py](../backend/schemas.py) | Project and issue routes, request validation, and transaction boundaries. |
| [auth.py](../backend/auth.py), [access.py](../backend/access.py), [teams.py](../backend/teams.py) | Login, recovery, workspace and resource authorization, invitations, and membership changes. |
| [models.py](../backend/models.py), [search.py](../backend/search.py), [concurrency.py](../backend/concurrency.py) | Database relationships, scoped search and pages, edit versions, and retry keys. |
| [discussion.py](../backend/discussion.py), [activity.py](../backend/activity.py), [notifications.py](../backend/notifications.py), [worker.py](../backend/worker.py) | Author-owned comments, change history, queued jobs, and inbox delivery. |
| [Backend tests](../tests/), [browser workflows](../frontend/e2e/workflows.spec.ts), [CI workflow](../.github/workflows/checks.yml) | Failure cases, concurrent requests, end-to-end workflows, and release checks. |

The data model starts with a **workspace**, the boundary for each team’s data. Users join through a membership record that holds their Owner or Member role. A workspace contains projects, projects contain issues, and issues have comments. Owners manage projects and membership. Members can work on issues and comment. Only the author can edit or delete a comment, even when another user is an Owner. Activity entries track issue and comment events, and notification jobs link events to individual recipients. [Database models](../backend/models.py) · [Collaboration](collaboration.md)

### Walk through an issue assignment

1. The React editor sends a `PUT` to the issue endpoint with the new assignee, the other editable issue fields, the current version in `If-Match`, and the session’s `X-CSRF-Token`. The browser sends the session cookie.
2. FastAPI validates the request and session. It resolves the issue through its project and workspace, takes the workspace row lock, checks current membership, and compares the version. The proposed assignee must also be a current workspace member.
3. On a change, the route writes the issue and records the changed fields with their previous and new values. When a new assignment is to someone other than the actor, it also adds a notification job. PostgreSQL commits all three together. An actual issue change advances its version.
4. The worker polls PostgreSQL, locks the workspace and a due job, and rechecks whether the recipient still has access and is still the assignee. It writes the inbox entry and marks the job delivered in one transaction. Refreshing the recipient’s inbox shows the result.

[Issue update route](../backend/main.py) · [Activity writer](../backend/activity.py) · [Notification jobs](../backend/notifications.py) · [Worker](../backend/worker.py)

## Challenges and how I solved them

### 1. Keep workspace data private while adding accounts

**Problem.** The early app had an unauthenticated workspace. Automatically giving that data to the first person who registered would grant access based on signup order.

**What I did.** The migration preserved the legacy workspace and left it unclaimed. An explicit local operator action can grant access. For current requests, the API looks up membership, scopes projects and issues through the workspace, and applies role checks on the server. An outsider gets a 404 for a private resource. A Member attempting an Owner-only action in their own workspace gets a 403.

**Evidence.** Integration tests covered outsider reads and writes, Member restrictions, and explicit legacy claims. A pre-migration snapshot was compared with the migrated data. [Workspace decision](decisions/005-workspace-boundaries-and-legacy-data.md) · [Verification](verification.md)

### 2. Keep one Owner and prevent assignments to removed members

**Problem.** Two Owners can each see the other as an Owner and simultaneously demote or remove themselves. An issue update can also race a member removal.

**What I did.** I used a workspace row lock, which makes competing writes that need the same lock wait until the current transaction finishes. Membership-sensitive writes check current state after acquiring it. Demotion and removal protect the final Owner, and removal clears the departing member’s assignments in the same transaction while keeping their earlier contributions.

**Tradeoff and evidence.** This keeps the rules understandable and lets different workspaces make progress independently. A busy workspace can serialize otherwise unrelated writes. Independent PostgreSQL connections exercised simultaneous Owner changes. [Membership decision](decisions/006-invitations-and-membership.md) · [Assignment decision](decisions/007-assignment-and-board.md) · [Concurrency tests](../tests/test_team_concurrency.py)

### 3. Handle stale edits and lost create responses

**Problem.** Two users can open version 4 of an issue. If both save, the second save could overwrite the first. Separately, the server can commit a create while the client loses the response and retries.

**What I did.** For edits, the API checks the version in `If-Match`, and SQLAlchemy includes the version in the database update or delete condition. After the first edit commits version 5, the second receives 412 and the UI keeps its draft. For issue and comment creation, the client sends an `Idempotency-Key`, a unique value for one intended creation. The database records the user, key hash, operation scope, normalized payload hash, and created resource ID in the same transaction as the change. A user row lock, acquired after the workspace lock, serializes that user’s competing creates even across workspaces.

**Tradeoff and evidence.** The user resolves conflicting edits explicitly, and retry protection lasts 24 hours for the two supported create operations. Tests with simultaneous requests verified one winning edit and one creation effect per matching key. [Concurrency decision](decisions/010-conflicts-and-creation-retries.md) · [Request race tests](../tests/test_request_races.py)

### 4. Keep activity and notifications consistent after a failure

**Problem.** If the API saves an issue and then separately queues its notification, a crash between those steps could lose the notification. A worker can also stop after attempting delivery.

**What I did.** I used a **transactional outbox**, meaning a job is saved in the same database transaction as the change that triggers it. The worker uses `SKIP LOCKED`, which lets another worker choose work in a different unlocked workspace. A unique inbox receipt per job and one transaction for delivery and job completion protect against duplicate inbox entries. A crash before commit rolls back both. Failed attempts wait progressively longer, stop after five attempts, and can be retried by an Owner.

**Tradeoff and evidence.** PostgreSQL handles both the queue and the in-app inbox, so the critical delivery transaction stays local. Polling adds latency, comment jobs grow with workspace membership, and the worker shares database capacity with the API. Tests covered enqueue rollback, competing workers, process crash and restart, stale jobs, and retry exhaustion. [Worker decision](decisions/011-postgresql-notification-worker.md) · [Notification tests](../tests/test_notifications.py)

### 5. Catch a UI defect that simulated-browser tests missed

**Problem.** Metadata squeezed issue titles on narrow lists. A separate board defect appeared just above the 850px breakpoint, where the card laid out metadata, the title, and the assignee side by side. A title could wrap one letter at a time.

**What I did.** I gave narrow list titles their own row, stacked the search controls on narrow screens, and used a vertical grid for board cards at every width. I added a layout assertion to the existing Playwright workflow that failed at 851px before the board fix. The check now covers widths from 320px to 1440px.

**Evidence.** Real-browser checks and screenshot review established the layout behavior. The browser suite also checks dialog keyboard focus and runs axe accessibility scans in selected states. [Browser decision](decisions/014-browser-demonstration.md) · [Browser workflow](../frontend/e2e/workflows.spec.ts)

## Other design tradeoffs

| Decision | Why I chose it | Cost or limitation |
| --- | --- | --- |
| One FastAPI application and a separate worker | Explicit routes and shared PostgreSQL transactions kept the code easy to trace, with fewer services to run. | The packaged API and worker share a release and, in the hosting plan, a container lifecycle. |
| Opaque, database-backed sessions | An opaque token is a random identifier with no user claims inside it. Server-side lookup makes logout and recovery revocation straightforward compared with self-contained JWTs. | A session lookup adds a database read to authenticated requests. |
| PostgreSQL cursor pagination | A cursor carries the last seen ID. Fetching lower IDs avoids the positional shifts of offset pagination, and the first page’s maximum ID excludes later higher-ID inserts. | Edits and deletions can change later matches and counts. The board shows the current page, and substring matching and counts still examine matching project rows. |
| One issue model for list and board | Both views use the same issue records and status update path. Select controls support keyboard interaction. | The board uses explicit status changes and refresh for others’ updates. |
| Restrict project deletion while issues remain | The PostgreSQL foreign key prevents accidental cascading issue deletion and protects the relationship even if requests overlap. | Users must clear the issues first. Deletion is permanent through the application. |
| One-use recovery codes | Recovery can revoke existing sessions and replace the code without email infrastructure. | Users must keep the code. Losing both password and code requires operator help. |

[Application structure](decisions/001-small-explicit-application.md) · [Deletion rule](decisions/003-preserve-project-contents.md) · [Sessions](decisions/004-opaque-sessions-and-passwords.md) · [Search](decisions/009-scoped-search-and-pages.md) · [Release security](decisions/012-release-security.md)

## Practice questions and answers

**What’s the difference between authentication, authorization, and CSRF protection here?**

Authentication identifies the user through an eight-hour server-side session. Passwords use Argon2id, which makes password guesses expensive. The browser stores a random session token in an HttpOnly, SameSite=Strict cookie, and the database stores its hash. Production also sets Secure so the cookie travels over HTTPS. Authorization checks current workspace membership, role, resource relationships, and comment ownership. CSRF means a foreign site tries to make the browser send an unwanted authenticated request. The app checks browser Origins and requires the per-session token on authenticated writes. [Authentication](../backend/auth.py) · [Request middleware](../backend/main.py) · [Authorization](../backend/access.py)

**Why do you need both a lock and a version?**

The lock serializes database work so membership and assignment rules can be checked against current state. It lasts for the transaction. A version detects that the user’s draft is out of date after they have spent time editing in the browser. The API returns 428 for a missing `If-Match`, 422 for a malformed version, and 412 when a valid version is stale. [Concurrency decision](decisions/010-conflicts-and-creation-retries.md)

**What happens when a request is retried with the same key?**

For a permitted issue or comment create, the same key, scope, and payload within 24 hours return the same resource ID and its current representation. A different payload or scope returns 409. If the created resource was deleted and the parent remains accessible, it returns 410. Current authorization still applies before replay. A transaction rollback leaves the key available for another attempt. [Concurrency decision](decisions/010-conflicts-and-creation-retries.md)

**How does search work and what would you optimize first?**

The API checks access to the project, then does literal case-insensitive substring matching on title or description and combines it with status, priority, and assignee filters. Page queries sort by descending ID, use `before_id` to continue, and carry `through_id` as the ceiling. The `(project_id, id)` index supports scoped ID queries. If search slows as data grows, I would inspect query plans and measure substring and count costs before considering a trigram index, which indexes short character sequences to support substring search. [Search code](../backend/search.py) · [Search decision](decisions/009-scoped-search-and-pages.md)

**What happens to an old notification if someone is removed from a workspace?**

The worker cancels pending jobs when the recipient has lost membership. Inbox reads and mark-as-read requests also check current membership, so a previously delivered entry from that workspace becomes inaccessible to the removed user. Jobs can also be cancelled if an issue or triggering comment is deleted, or an assignee changes. [Worker](../backend/worker.py) · [Inbox access](../backend/notifications.py)

**What happens to history when an issue is deleted?**

Its comments are deleted, and project history retains the issue number and activity events while the project exists. Comment events record the comment ID without keeping the old body. History helps the team understand issue and comment changes, and database operators can still modify it. [Activity decision](decisions/008-comments-and-atomic-history.md)

**Why PostgreSQL for development and tests?**

The application relies on PostgreSQL constraints, row locks, and `SKIP LOCKED`. Tests against the same engine exercise those behaviors. Windows development uses project-local PostgreSQL binaries with separate development and test databases, and CI starts a PostgreSQL service on Linux. This avoids requiring a machine-wide database service for the ordinary local setup. [PostgreSQL decision](decisions/002-project-local-postgresql.md) · [Test fixtures](../tests/conftest.py)

**How did you verify recovery?**

I ran `pg_dump` and `pg_restore` into an empty isolated database and compared fingerprints for every table and sequence. I then verified that restored sessions and recovery codes were revoked, pending notification delivery happened once, and a new insert succeeded. A real cutover would also need to reconcile password changes, invitations, and memberships that happened after the backup. [Recovery decision](decisions/013-release-recovery.md) · [Operations](operations.md)

**Is it deployed, and what makes the release test meaningful?**

It runs locally. CI built the actual non-root Docker image, applied migrations to a fresh database, served the compiled UI, tested HTTPS with a test certificate authority and secure cookies, and verified worker delivery. Public deployment is deferred. Actual host proxy behavior, public TLS, cold starts, and free-tier limits remain to be verified if hosting resumes. [CI evidence](ci-verification.json) · [Operations](operations.md)

**How can the API be alive while the release is unready?**

`/api/live` checks that the API responds. `/api/ready` also checks the database, the migration revision, and a worker heartbeat at most 60 seconds old. That heartbeat shows the worker polled recently. Owners inspect delivery status to see whether individual jobs succeeded. [Monitoring](../backend/monitoring.py) · [Operations](operations.md)

**What would you change at higher scale?**

I would first measure workspace lock wait time, search and count latency, and how long jobs stay pending. Those signals would guide whether to narrow lock scope, tune PostgreSQL queries, or separate worker capacity from the API. I would keep the transaction that saves each change and its notification jobs together. [Search decision](decisions/009-scoped-search-and-pages.md) · [Worker decision](decisions/011-postgresql-notification-worker.md)

## Numbers you can cite

- **Release CI at commit `08cffbb`** passed 143 backend tests, 34 interface tests, and five real-browser workflows. Cite those as the recorded release run. [CI evidence](ci-verification.json)
- **Search measurements** used 15,000 fictional issues across three projects, with 30 warm runs per case on local PostgreSQL. The p95, the time at or below which 95% of samples completed, was 2.196 ms for the first page and 4.534 ms for a literal substring search. The timings include query work and counts and exclude HTTP. [Search measurements](search-measurements.json)
- **Mixed HTTPS workload in release CI** used four warm authenticated clients, 200 requests, and 10,031 fictional issues. It recorded zero unexpected statuses and 73.9 ms overall p95. Comment and issue creation had slower tails, at 441.61 ms and 415.19 ms p95 respectively. These are single-runner measurements with warm connections and no production capacity or availability guarantee. [CI evidence](ci-verification.json)

## Five-minute demo to rehearse

Use the repo root as the working directory in PowerShell. Follow the [Windows setup](../README.md#windows-setup) to start PostgreSQL, apply migrations, and start FastAPI, Vite, and the worker. The expected results are PostgreSQL on port 55432, migration `007 (head)`, the sign-in page at `http://127.0.0.1:5173/`, and a worker polling message. Follow the [fictional demo seed instructions](architecture.md#clean-setup-and-fictional-demo) for the two accounts, three projects, and 31 issues.

1. Sign in as Owner and open **Customer portal**. Show the search filters, a second page, and the same records on the board.
2. Open the same workspace as Member in a separate browser session. Show the difference in permissions and point to the backend access check.
3. Open one issue in both sessions. Save the Owner edit first, then try to save the Member’s old draft. Show the conflict and the retained text.
4. Assign the issue to the other account and add a comment. Show the activity entries and open the recipient’s inbox with the worker running.
5. Close by explaining the transaction boundary and what you verified in CI. If asked for a live link, describe the local demo and the deferred public deployment.
