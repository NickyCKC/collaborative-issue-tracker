# Collaborative Issue Tracker

Status reviewed: October 28, 2026 (Singapore). Milestones 1-11 are complete. Local release preparation, reliability verification and browser polish for 12-14 are implemented; updated CI/container checks and public free hosting remain outstanding. The application runs locally, and the repository is private. No public deployment or paid service is claimed.

## Project description

A full-stack web application for teams to organize projects, assign and track issues, discuss work, and receive in-app notifications. Each workspace has its own members and permissions. The backend checks access for every request and protects saved work against stale edits and repeated creation requests.

## Technology stack

| Component | Technology and purpose |
| --- | --- |
| Frontend | React and TypeScript for the interface; Vite for local development and builds |
| Backend | Python and FastAPI for HTTP endpoints, validation, authentication and permissions |
| Database | PostgreSQL for application data, sessions, activity history and notification jobs |
| Database access | SQLAlchemy for queries and transactions; Alembic for versioned schema changes |
| Authentication | Argon2id password hashing and expiring server-stored cookie sessions |
| Background processing | A separate Python worker that reads PostgreSQL jobs and delivers inbox notifications |
| Verification | pytest, real PostgreSQL integration tests, Vitest, Testing Library, TypeScript checks and GitHub Actions |

The browser communicates with FastAPI, which reads and writes PostgreSQL. The notification worker runs separately and uses the same database. No message broker or email provider is required.

## Implemented capabilities

### Accounts and workspace permissions

- Account registration, sign-in, sign-out and session restoration after refresh.
- Salted Argon2id password hashes; passwords are not stored as plaintext.
- Expiring, revocable server-stored sessions, HttpOnly/SameSite cookies, and CSRF/origin checks on writes.
- Private workspaces with Owner and Member roles, enforced by the API.
- Owners manage workspace settings, projects and membership; Members work on issues and comments.
- Username-bound invitations that expire after 48 hours, work once and can be revoked. Only a hash of the invitation code is stored.
- Member promotion, demotion and removal, with protection against removing or demoting the final Owner, including simultaneous requests.
- Member removal clears their assignments and prevents further workspace access while preserving their earlier contributions.

### Projects, issues and discussion

- Create, view, edit and delete projects and issues, with input validation and persistent storage.
- Issue descriptions, priorities, statuses and assignment to current workspace members.
- List and three-column board views that use the same issue records.
- Plain-text comments with author-only edit/delete permissions, including against other Owners.
- Activity history for issue and comment changes, including before/after values for changed issue fields.
- Database transactions save a change and its activity together: either both succeed or both roll back.
- Deleted-issue activity remains available in project history; nonempty projects cannot be deleted.

### Search and request correctness

- Literal, case-insensitive title/description search combined with status, priority and assignee filters.
- ID-based pagination with an insert ceiling, so new issues do not shift an ongoing browse. Edits and deletions can still change matches.
- Bounded loading of comments, activity, notifications and notification-delivery records.
- Record versions reject stale edits and applicable deletes instead of silently overwriting newer changes.
- The interface retains rejected drafts until the user explicitly reloads the latest record.
- Durable retry keys prevent duplicate issue/comment creation for matching requests from the same user within 24 hours. This protection applies to these selected creation operations, not every endpoint.

### Background notifications

- New assignments notify the assignee, excluding self-assignment; new comments notify other current workspace members.
- Notification jobs are committed with the triggering change and activity, preventing a saved change from losing its queued notification.
- A separate worker delivers notifications to a private in-app inbox.
- Transaction locks and a unique receipt prevent duplicate inbox effects when workers compete or restart.
- Delivery rechecks membership and cancels obsolete notifications, such as an assignment that no longer applies.
- Failed delivery uses increasing retry delays and stops after five failed attempts per batch.
- Owners can inspect delivery states, sanitized errors and attempt counts, and explicitly retry failed jobs.
- Recipients can open notified issues and mark notifications read. Removed members lose visibility of that workspace's notifications.

## Verification already recorded

The milestone-11 checkpoint records **129 passing backend tests and 34 passing interface tests**, locally and in GitHub Actions from a clean checkout. Database migrations, schema comparison, dependency checks and the production frontend build also passed. These are recorded results, not a claim that tests were rerun when this summary was written.

Verification includes actual HTTP requests through the frontend proxy, independent PostgreSQL transactions for competing edits and duplicate creates, injected failures to check rollback and retry limits, and a worker subprocess crash before commit followed by recovery in fresh processes.

Query measurements used 15,000 fictional issues and explicitly excluded HTTP and concurrent load. They establish local query behavior under the recorded conditions, not production response times or supported user capacity. See [the measurements](search-measurements.json).

The latest local checkpoint passes **143 backend tests, 34 interface tests and five real-browser workflows**. Browser checks cover account recovery, pagination/filters/board, conflicting edits, comments/notifications, selected accessibility scans and keyboard focus. Desktop and narrow screenshots were reviewed. Automated scans do not establish full accessibility conformance.

Release work adds a non-root Docker package, same-origin compiled frontend, explicit production security configuration, PostgreSQL-backed authentication limits, one-use recovery codes, readiness/worker monitoring and private structured request logs. A four-client local HTTPS workload on 10,031 fictional issues completed 200 requests with no unexpected statuses. Full table/sequence backup restoration, session/code revocation, restart/retry preservation and pending notification delivery were verified. Conditions and measured times are in [release-verification.json](release-verification.json); these are not cloud capacity or real-user results.

## Remaining work

| Milestone | Yet to implement or finish |
| --- | --- |
| **12. Prepare and deploy** | Observe clean-checkout/container checks, obtain free-only hosting access and deploy/verify real hosted HTTPS environments. Packaging, local production gates and monitoring are implemented. |
| **13. Verify reliability and performance** | Confirm local workload/recovery checks in clean-checkout CI; local measurements and restoration are recorded. No cloud SLA/capacity claim. |
| **14. Polish and demonstrate** | Confirm real-browser checks in clean-checkout CI; local browser/visual checks, fictional demo, architecture and walkthrough are implemented. |

Current limitations also include explicit refreshes rather than live synchronization, in-app notifications rather than email/push delivery, and no production usage, availability or throughput claim. Those are current boundaries, not promises that every omitted feature will be added in milestones 12-14.

## Resume wording supported by the current implementation

**Collaborative Issue Tracker — React, TypeScript, Python, FastAPI, PostgreSQL**

Full-stack project with locally verified release/recovery and browser workflows; public deployment pending.

- Built a collaborative issue tracker with private workspaces, API-enforced Owner/Member permissions, expiring invitations, issue assignment, board views, comments, search and pagination.
- Implemented version-based edit conflict detection, 24-hour retry-key protection for issue/comment creation, and transactional activity history to protect shared updates.
- Developed a PostgreSQL-backed notification worker with bounded retries and crash recovery; verified the current local application with 143 backend tests, 34 interface tests and five real-browser workflows.

These bullets describe implemented work. Do not add deployment, real-user adoption, production latency, business impact or reliability claims until those have been established and recorded. Update this summary as later milestones are completed.

## Supporting documents

- [Milestone checklist](../MILESTONES.md)
- [Setup and feature overview](../README.md)
- [Milestones 9-11 delivery evidence and walkthrough](search-concurrency-notifications.md)
- [Verification history](verification.md)
- [Implementation decisions](decisions/)
