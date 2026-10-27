# Milestones and progress

Completion means implemented and verified against the acceptance checks below. This file separates observed capabilities from future plans. Detailed current evidence and limitations: [docs/verification.md](docs/verification.md).

- [x] **1. Define the application** — [design](docs/design.md), user journeys, screen sketches, rules, API outline, schema, and [decision notes](docs/decisions/).
- [x] **2. Establish the project foundation** — React/TypeScript, FastAPI, PostgreSQL, configuration, migrations, automated checks, and fresh database setup. Local and hosted checks passed; see verification record.
- [x] **3. Build the first working issue flow** — local workspace; create/view/edit/delete projects and issues through the interface, persistent data, input validation, and safe project deletion. API, UI interaction, and real HTTP checks passed. Live browser visual QA is not claimed.
- [x] **4. Add accounts and secure sessions** — registration, Argon2id passwords, expiring/revocable cookie sessions, CSRF/Origin protection, local recovery, and local/hosted checks complete. Public access remains gated.
- [x] **5. Add workspaces and permissions** — private workspaces, Owner/Member roles, member directory, scoped API checks, explicit legacy-data handling, and local/hosted checks complete. Invitation management is recorded separately in milestone 6.
- [x] **6. Add invitations and membership management** — expiring single-use invitations, member removal, and protection of the last owner.
- [x] **7. Complete issue management** — assignment, list/board views, status/priority changes, consistent views, and rejection of invalid assignees.
- [x] **8. Add comments and activity history** — author permissions, discussion threads, and changes recorded atomically with their history.
- [x] **9. Add search, filtering, and pagination** — correct scoped search, stable pages, and representative query measurements.
- [x] **10. Handle competing and repeated requests** — version-based conflict detection and duplicate protection for selected operations; tested concurrent/retried requests.
- [x] **11. Add background notifications** — persistent notification jobs, worker recovery, bounded retries, and observable failed delivery.
- [ ] **12. Prepare and deploy** — reproducible packaging, hosted environments, automated release checks, secure configuration, HTTPS, and monitoring.
- [x] **13. Verify reliability and performance** — documented simulated workload, response/error measurements, backup restoration, and release recovery, verified locally and in clean-checkout CI.
- [x] **14. Polish and demonstrate** — responsive/accessibility checks, browser end-to-end checks, fictional demo workspace, architecture guide, and clean-setup walkthrough, verified locally and in CI within the documented scope.

## Current milestone acceptance

### 1 — design

- [x] Walk through project creation → issue creation → issue edit → deletion.
- [x] Define table relationships, field constraints, statuses, and deletion behavior.
- [x] Sketch empty, project, editor, and narrow-screen states.
- [x] Record architecture choices, alternatives, and stage limitations.

### 2 — foundation

- [x] Install pinned dependencies and build/type-check the frontend.
- [x] Connect frontend → API → PostgreSQL.
- [x] Recreate an empty database from migrations and verify no model/schema drift.
- [x] Run API tests, interface tests, dependency checks, and hosted checks.
- [x] Document verified Windows commands and review tracked files for secrets/generated data.

### 3 — first issue flow

- [x] Create, read, edit, and delete projects and issues.
- [x] Verify blank/oversized fields, invalid enums, missing records, and wrong-project routes.
- [x] Verify nonempty-project deletion is rejected without data loss.
- [x] Verify interface loading/error/empty states and preservation of failed form input.
- [x] Verify persisted records after a new API process starts.
- [x] Record the exact interface/API verification scope and remaining limitations.

### 4 — accounts and sessions

- [x] Register normalized usernames with validated passwords and Argon2id hashes.
- [x] Sign in, restore sessions after refresh, sign out, and enforce absolute expiry.
- [x] Reject missing/invented/expired sessions and replayed logged-out cookies.
- [x] Use HttpOnly/SameSite cookies, CSRF checks, Origin checks, no-store responses, and redacted validation errors.
- [x] Verify the same session survives a new backend process.
- [x] Provide local operator recovery that revokes all account sessions; document the public registration/recovery gate.
- [x] Confirm final hosted checks and push the completion record.

### 5 — workspace boundaries

- [x] Create private workspaces with initial Owner membership in one transaction.
- [x] List/switch only accessible workspaces; display the member directory and role.
- [x] Enforce Owner-only workspace rename/project management and Member issue access in the backend.
- [x] Reject outsider reads/writes for workspace, directory, project, and issue routes.
- [x] Verify direct API bypass attempts, forged fields, and current membership rechecks.
- [x] Preserve legacy development data without automatically granting it to a registrant.
- [x] Provide explicit local operator claim/demo-member tools without starting the invitation milestone.
- [x] Confirm final hosted checks and push the completion record.

### 6 - invitations and membership

- [x] Create username-bound 48-hour invitations; show raw codes only at creation.
- [x] Reject expired, revoked, reused and wrong-account codes; store only token hashes.
- [x] Enforce Owner-only management and protect the last owner.
- [x] Verify simultaneous owner demotion/removal with separate PostgreSQL connections.
- [x] Remove workspace access on the next request and clear assignments atomically.

### 7 - issue management

- [x] Assign/unassign issues to current members; reject invalid/nonmember IDs.
- [x] Provide list and board views using the same records.
- [x] Preserve title, description, priority and assignment during board moves.
- [x] Verify editor/board/list consistency and durable writes through HTTP.

### 8 - discussion and activity

- [x] Restrict comment edit/delete to the author, including against other Owners.
- [x] Record issue/comment changes and removal-driven unassignment atomically.
- [x] Inject history failures and verify issue/comment rollback.
- [x] Retain deleted-issue activity and mark earlier issues as imported.
- [x] Verify plain-text rendering, confirmations and failed-save input retention.
- [x] Preserve existing data; record checks and limits in [collaboration delivery](docs/collaboration.md).
- [x] Push the implementation to the private repository and pass clean-checkout hosted checks.

### 9 - search, filtering and pagination

- [x] Literal title/description search with combined status, priority and assignee filters.
- [x] Preserve project scope, reject invalid queries and bound page sizes.
- [x] Use ID cursors and an insert ceiling; verify no skips/repeats after inserts/deletes.
- [x] Reset navigation on filter/project changes; show current-page board limits and filtered counts.
- [x] Bound comment and activity loading with explicit older-entry controls.
- [x] Record repeatable fictional query measurements and actual plans in docs/search-measurements.json.

### 10 - conflicting edits and repeated requests

- [x] Require versions for workspace/project/issue/comment edits and applicable deletes.
- [x] Reject stale writes and preserve rejected drafts until an explicit reload.
- [x] Increment versions on changes including removal-driven unassignment.
- [x] Protect issue/comment creation with user-scoped durable retry keys for 24 hours.
- [x] Reject changed payload/scope reuse, prevent resurrection after deletion, and roll back unused keys on failure.
- [x] Test simultaneous stale edits and duplicate creates using independent PostgreSQL transactions.
- [x] Verify headers, conflicts and replay through the real HTTP proxy; document limitations.

### 11 - background notifications

- [x] Commit recipient jobs with issue/comment activity; enqueue failure rolls back the whole change.
- [x] Run a separate PostgreSQL worker and deliver a durable in-app inbox.
- [x] Recheck membership and cancel obsolete assignments/comments before delivery.
- [x] Retry with backoff up to five attempts; expose sanitized failures and Owner-controlled retry.
- [x] Prevent duplicate inbox effects with transaction locks and a unique job receipt.
- [x] Verify actual worker process crash/restart, competing workers, partial rollback, retry exhaustion and access boundaries.
- [x] Provide inbox/read/open/older-entry controls and Owner delivery filtering/retry controls.
- [x] Pass 129 local backend tests, 34 interface tests, build, schema/dependency checks and separate-process HTTP delivery.
- [x] Confirm final hosted checks and push the completion record.

### 12 - prepare and deploy

Public deployment is deferred at the user's request (October 28, 2026). Keep the application local. The remaining hosting checks below stay unchecked; resuming public deployment requires a new instruction and must remain free.

- [x] Build one same-origin release with pinned dependencies and non-root Docker packaging.
- [x] Add production configuration gates, shared authentication limits, one-use recovery codes, body limits and browser security headers.
- [x] Verify local production HTTPS, secure cookies, sanitized errors and readiness/worker heartbeat signals.
- [x] Prepare a free-only hosting manifest and document its sleep/notification limitations.
- [x] Observe updated clean-checkout CI and the actual release-container check passing.
- [ ] Obtain hosting access with no payment methods or chargeable overages; deploy isolated hosted environments.
- [ ] Verify actual public HTTPS, proxy/client identity, permissions/recovery, monitoring and worker delivery; record URL and commit.

### 13 - reliability and performance

- [x] Record a four-client, 200-request mixed HTTPS workload on 10,031 fictional issues, including response/error distributions and conditions.
- [x] Verify process restart preserves sessions/retry keys and invalid production configuration is rejected.
- [x] Back up and restore all tables/sequences into a fresh database; compare fingerprints.
- [x] Revoke restored sessions/codes, verify pending delivery occurs once, and confirm fresh inserts work.
- [x] Document safe backup/release recovery steps and limits; no cloud capacity or recovery-time guarantee.
- [x] Confirm the same recovery checks from the clean-checkout CI environment.

### 14 - polish and demonstrate

- [x] Pass five real-browser workflows for accounts/recovery, pagination/filtering, conflicting edits, comments/notifications and responsive/keyboard behavior.
- [x] Review desktop and 390px screenshots; fix observed contrast and dialog-focus defects.
- [x] Run axe scans on selected login/recovery/desktop/narrow-board states with zero reported violations; document limited scope.
- [x] Provide an atomic fictional demo seed, architecture guide and Windows clean-setup/demo walkthrough.
- [x] Confirm real-browser checks in clean-checkout CI.

Milestones 13-14 are complete. Milestone 12 release preparation is verified, including the actual container, in [CI run 40537239172](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40537239172) at commit `08cffbb`. Public hosted environments and public HTTPS/proxy checks remain open. See [operations](docs/operations.md), [architecture](docs/architecture.md), [release measurements](docs/release-verification.json), [browser evidence](docs/browser-verification.json) and [CI evidence](docs/ci-verification.json). No paid service or public deployment is claimed.
