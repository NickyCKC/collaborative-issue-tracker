# Current checkpoint

Walkthrough layout follow-up: narrow list titles now keep their own row, with wrapping metadata underneath; Search stacks beneath its input up to 850px. The regression check reproduced insufficient title space before the fix and passes at 320/390/561/640/850px afterward. The frontend build, 34 interface tests and five real-browser workflows pass locally, including selected axe scans and keyboard checks. New 390px row/filter screenshots were visually reviewed. The CI run linked below remains the earlier release checkpoint until the follow-up run completes.

The list/search follow-up passed [CI run 40715708193](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40715708193) at `aeb40b2`. A later screenshot exposed a separate board issue at wider viewports. A board-specific regression failed at 851px before the fix; vertically stacking the card contents now passes at 320/390/561/640/850/851/1024/1440px. The frontend builds and all five browser workflows pass locally, with the board-card screenshot reviewed. CI for this latest board fix is a separate check.

October 28, 2026 (Singapore): milestones 12-14 local work passes 143 PostgreSQL-backed backend tests, 34 interface tests and five real-Chrome workflows. Alembic reports no schema drift, pip reports no broken requirements, the frontend builds, and npm audit reports zero vulnerabilities at this checkpoint. There is one upstream Starlette/TestClient HTTPX deprecation warning; it does not fail tests.

The [release report](release-verification.json) records 200 local HTTPS requests across four clients and 10,031 initial fictional issues: zero unexpected statuses, median 18.27ms, p95 54.65ms, p99 93.31ms and maximum 197.98ms. Timing includes HTTP/TLS/request processing on one machine with warm sessions and keep-alive connections; it is not cloud capacity, cold-start latency or a service guarantee. The workload uses a 0.1-second worker interval; the intended free deployment uses 15 seconds.

Native PostgreSQL 18.4 backup/restoration matched every table and sequence fingerprint. Fresh-process checks verified session/retry persistence, refusal of invalid release configuration, revoked restored sessions/codes, pending notification delivery exactly once and successful post-restore insertion. These are controlled drills, not scheduled off-machine backups or a measured recovery-time objective.

After migration 007, every pre-existing column/row in users, workspaces, memberships, projects, issues, comments, activities and invitations matched the pre-migration local snapshot. The existing development API was restarted on the current code and `/api/ready` reported database, schema and worker healthy. The snapshot is retained; it is not included in Git.

The [browser report](browser-verification.json) records five passed workflows with no skips, failures or flaky retries. Reviewed screenshots cover 1440x960 desktop and 390x844 narrow layout; keyboard cycling/return and selected axe WCAG A/AA scans passed. This is not full accessibility certification, physical-mobile testing or multi-browser coverage. Disposable test data was isolated from existing application data.

[Clean-checkout CI run 40537239172](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40537239172) passed at `08cffbb`: migrations/schema comparison, 143 backend tests, 34 interface tests, frontend build, HTTPS workload/restoration, five Chromium workflows and the actual pinned Docker image. The image ran as UID 10001, migrated a fresh database, served the compiled frontend over test HTTPS, set secure cookies, enforced the authenticated invitation flow and delivered through its separate worker. Retained [CI aggregates](ci-verification.json) distinguish these results from the Windows measurements. The preceding run exposed a missing Ubuntu backup-client repository; the workflow now installs clients from PostgreSQL's official repository.

Public free hosting remains an outstanding milestone-12 gate; no deployment is claimed. Milestones 13-14 are complete within the stated local/CI verification scope. Operations, limitations and reproduction commands are in [operations](operations.md) and [architecture/demo](architecture.md).

Milestones 9-11 historical checkpoint: 129 local PostgreSQL tests and 34 interface tests passed. See [delivery](search-concurrency-notifications.md) for search measurements, concurrent/retried requests and worker recovery. Clean-checkout verification passed in [run 40198511008](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40198511008). Older checkpoints below remain historical evidence.

# Verification record

## Milestones 4–5 — October 25, 2026 (Asia/Singapore)

Milestones 4–5 are implemented and verified locally and on GitHub. The repository remains private. Work stops before milestone 6 for the walkthrough.

| Check | Observed result and scope |
| --- | --- |
| PostgreSQL integration suite | **72 passed**, including original lifecycle/validation checks plus accounts, cookie/session properties, expiry, replayed logout cookies, login rotation, CSRF/Origins, protected routes, password-reset revocation, workspace creation/roles, outsider reads/writes, Member restrictions, and local operator tools |
| Interface suite | **17 passed** in jsdom: retained original workflows plus sign-in/registration/logout, workspace creation/switch/rename, directory, hidden Owner controls for Members, expired-session clearing, failed login, and CSRF request headers |
| Build | TypeScript and Vite production build passed |
| Database/model consistency | Migration 002 applied; `alembic check` reported no new upgrade operations |
| Dependencies | `pip check` passed; `npm audit` reported zero known vulnerabilities at the time checked |
| Actual HTTP | `python -m scripts.http_check` passed through the running Vite proxy, API, and PostgreSQL: two accounts, denied outsider access, local Member provisioning, restricted project creation, allowed issue update, project deletion guard, workspace rename, and logout |
| Session persistence | A temporary account/session/workspace was created over HTTP; the API process was stopped and replaced; the original cookie still resolved the same user and Owner membership; logout then invalidated it |
| Existing data | Local snapshot `issue_tracker_before_m4` taken before migration; legacy workspace/project/issue rows matched the snapshot afterward; temporary verification records were removed |
| Source hygiene | Passwords, cookie tokens, database files, local snapshots/settings, dependencies, and generated bundles stay outside Git |
| Hosted fresh-checkout checks | [Run 40110205916](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40110205916) passed on implementation commit `e4defbfa653ba0249c2f65eb97002bf5ece9ce7d`: fresh PostgreSQL service, migrations 001→002, schema comparison, Python dependency check, 72 API tests, clean npm installation, 17 interface tests, and TypeScript/production build |

No raw passwords, cookies, or session identifiers are included in this record. Existing Python/Node/PostgreSQL environment versions below still apply; added password-hashing versions are pinned in requirements.txt. The unchanged upstream Starlette test-client deprecation warning remains; all tests passed.

### Current limitations

- Local development only. Public registration/login abuse controls, verified identity/self-service recovery, HTTPS deployment/proxy setup, and a security review are not established. Operator recovery is a local maintenance tool.
- No invitations, role-change/removal API, assignment, comments, board, search/pagination, or background notifications. Milestone 6 has not begun.
- No duplicate-request guarantee or simultaneous-edit conflict detection yet.
- Real browser rendering/focus/layout inspection remains unverified; tests use jsdom plus actual HTTP, not a real browser. The earlier browser-tool stop is documented below.
- No production readiness, performance/load target, or comprehensive security certification is claimed.

## Historical milestones 1–3

Recorded on October 24, 2026 (Asia/Singapore). The historical results below describe the implementation at that checkpoint. Repository visibility was checked as private after creation.

## Observed results

| Check | Result and scope |
| --- | --- |
| API integration suite | **22 passed**, against real PostgreSQL; project/issue lifecycle, invalid fields and IDs, wrong-project access, nonempty-project deletion, and direct database constraints |
| Interface interaction suite | **8 passed**, using Testing Library and jsdom; initial view, empty-workspace creation, project editing, issue creation/edit/deletion, project-deletion guard, and request/save errors |
| TypeScript and production build | `npm run build` passed; production assets generated locally, excluded from Git |
| Migration application | Initial migration applied to development and dedicated test databases; repeat upgrade is a no-op |
| Model/schema comparison | `alembic check`: no new upgrade operations detected |
| Python dependency check | `pip check`: no broken requirements |
| JavaScript dependency audit | `npm audit`: zero known vulnerabilities at the time checked; this is not an application security certification |
| Real HTTP path | `scripts/http_check.py` passed through Vite `/api` proxy to FastAPI/PostgreSQL: served HTML, health, project/issue create/read/edit/delete, and 409 deletion guard |
| Process restart persistence | Created a temporary project and issue, stopped the original API process, started a new one, and retrieved the same records/status/priority through the frontend proxy; removed only those temporary records afterward |
| Source hygiene | Runtime database/credentials, virtual environment, dependency folders, and frontend build output confirmed ignored |
| Clean source installation | Extracted committed source without dependencies or generated files; standard `npm ci` succeeded, followed by 8 passing interface tests and a successful TypeScript/production build |
| Hosted GitHub checks | [Run 40105667369](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40105667369) passed on implementation commit `7ca99895117be0139076478343a5007010974105`: fresh Ubuntu checkout, PostgreSQL 18 service, pinned Python installation, migration/model checks, 22 API tests, clean npm installation, 8 interface tests, and frontend build |

Local environment: Windows x64, Python 3.13.14, Node 22.14.0, PostgreSQL 18.4, React 19.3.1, Vite 8.3.5, Vitest 4.1.12. Python dependencies are pinned in requirements.txt; JavaScript dependencies are locked in package-lock.json. Initial dependency installation encountered an npm 11.2 dependency-resolution bug; npm 11.21.1 completed installation. Standard npm 11.2 subsequently installed the locked clean source successfully. A compatible Vitest patch removed two reported development-dependency advisories before delivery.

The Python suite emits one upstream Starlette deprecation warning about its HTTPX test-client adapter. All checks pass; migration to that adapter's replacement is future dependency maintenance, not a hidden failed test.

### Limitations at the milestone 1–3 checkpoint

- Local, unauthenticated single-workspace development only. No production deployment.
- No users, permissions, invitations, assignment, comments, board, search, pagination, or background notifications.
- No duplicate-request guarantee or simultaneous-edit conflict handling yet.
- Browser automation stopped because the tool could not confidently determine the Chrome URL on Windows. No live screenshot, visual QA, or real-browser interaction pass is claimed. Interface interaction tests run in jsdom.
- Hosted checks verify the source in a clean Linux environment; they do not exercise the Windows local PostgreSQL runner. Local build output has not been publicly deployed.
