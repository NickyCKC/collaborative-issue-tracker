# Milestones and progress

Completion means implemented and verified against the acceptance checks below. This file separates observed capabilities from future plans. Detailed current evidence and limitations: [docs/verification.md](docs/verification.md).

- [x] **1. Define the application** — [design](docs/design.md), user journeys, screen sketches, rules, API outline, schema, and [decision notes](docs/decisions/).
- [ ] **2. Establish the project foundation** — React/TypeScript, FastAPI, PostgreSQL, configuration, migrations, automated checks, and fresh database setup. Verification in progress.
- [ ] **3. Build the first working issue flow** — local workspace; create/view/edit/delete projects and issues through the interface, persistent data, input validation, and safe project deletion. Verification in progress.
- [ ] **4. Add accounts and secure sessions** — registration, login/logout, password hashing, session expiry, and unauthenticated-request rejection. Resolve verification/recovery and registration-abuse controls before unrestricted public access.
- [ ] **5. Add workspaces and permissions** — workspace creation, membership, Owner/Member roles, and tested rejection of cross-workspace reads/writes.
- [ ] **6. Add invitations and membership management** — expiring single-use invitations, member removal, and protection of the last owner.
- [ ] **7. Complete issue management** — assignment, list/board views, status/priority changes, consistent views, and rejection of invalid assignees.
- [ ] **8. Add comments and activity history** — author permissions, discussion threads, and changes recorded atomically with their history.
- [ ] **9. Add search, filtering, and pagination** — correct scoped search, stable pages, and representative query measurements.
- [ ] **10. Handle competing and repeated requests** — version-based conflict detection and duplicate protection for selected operations; tested concurrent/retried requests.
- [ ] **11. Add background notifications** — persistent notification jobs, worker recovery, bounded retries, and observable failed delivery.
- [ ] **12. Prepare and deploy** — reproducible packaging, hosted environments, automated release checks, secure configuration, HTTPS, and monitoring.
- [ ] **13. Verify reliability and performance** — documented simulated workload, response/error measurements, backup restoration, and release recovery.
- [ ] **14. Polish and demonstrate** — responsive/accessibility checks, browser end-to-end checks, fictional demo workspace, architecture guide, and clean-setup walkthrough.

## Current milestone acceptance

### 1 — design

- [x] Walk through project creation → issue creation → issue edit → deletion.
- [x] Define table relationships, field constraints, statuses, and deletion behavior.
- [x] Sketch empty, project, editor, and narrow-screen states.
- [x] Record architecture choices, alternatives, and stage limitations.

### 2 — foundation

- [ ] Install pinned dependencies and build/type-check the frontend.
- [ ] Connect frontend → API → PostgreSQL.
- [ ] Recreate an empty database from migrations and verify no model/schema drift.
- [ ] Run API tests, interface tests, dependency checks, and hosted checks.
- [ ] Document verified Windows commands and review tracked files for secrets/generated data.

### 3 — first issue flow

- [ ] Create, read, edit, and delete projects and issues.
- [ ] Verify blank/oversized fields, invalid enums, missing records, and wrong-project routes.
- [ ] Verify nonempty-project deletion is rejected without data loss.
- [ ] Verify interface loading/error/empty states and preservation of failed form input.
- [ ] Verify persisted records after a new API process starts.
- [ ] Record the exact interface/API verification scope and remaining limitations.

No feature in milestones 4–14 is complete merely because a placeholder or plan exists.
