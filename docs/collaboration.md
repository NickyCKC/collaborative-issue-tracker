# Collaboration: milestones 6-8

Implemented locally on October 25, 2026. Stop before milestone 9 for the walkthrough. This extends the milestones 4-5 checkpoint in `accounts-and-workspaces.md`; that document's statements about future invitations describe the older checkpoint.

## What changed

Owners can create/revoke username-bound invitations, change roles and remove members. Codes expire in 48 hours, work once, and are displayed only after creation. There is no email sender: share the code yourself with the intended person. A person may register the invited username after creation. They use Join workspace after signing in. Acceptance grants Member access. Protect codes like temporary access credentials.

The last Owner cannot be removed or demoted. Membership-sensitive writes acquire a workspace row lock, meaning other changes to that workspace wait briefly until the transaction completes. This protects the owner and assignment rules even with concurrent membership changes. Removing a member clears their assignments and preserves comments/history. Their existing session cannot access this workspace on its next request.

Issue editors provide an assignee selector. List and board derive from the same records. Board status controls preserve the other editable fields. Comments and activity appear below the existing issue form. Only the comment author can edit/delete their comment. Project activity retains events from deleted issues. Comment bodies are plain text; activity records comment IDs, not old or deleted comment text. Earlier issues have an explicit imported event, not reconstructed history.

## Verification

- Local PostgreSQL integration suite: 93 tests passed; includes invitations, expiry/revocation/replay/wrong-account checks, Owner/Member/outsider rules, invalid assignees, comment author boundaries, field diffs, no-op events, deletion retention, CSRF and unauthenticated routes.
- Separate committed PostgreSQL connections exercise simultaneous owner demotion and removal. These test the database locking invariant rather than sharing a test transaction.
- Injected activity failures after database flush roll back the issue/comment and leave history unchanged.
- 25 interface tests pass in Testing Library/jsdom. New coverage includes code creation/revocation, removal confirmation, last-owner error, member-only directory, joining from an empty account, assignment, board/list consistency and failed moves, plain-text comments, author edit/delete and failed-save preservation.
- TypeScript/production build, dependency checks, and schema drift check pass. npm audit reports zero known vulnerabilities at verification time.
- `python -m scripts.http_check` passes through the actual Vite proxy, FastAPI process and PostgreSQL: registration, invitations/replay, assignment, comment permissions/edit/delete/history, removal/unassignment, last-owner protection, issue/project deletion and sign-out. It uses fictional temporary records and cleans up its own IDs.
- Migration 003 is applied. Comparison with the pre-migration database snapshot preserved all 13 original rows across the six existing tables; the one original issue has an imported event. No original rows were changed by verification.
- Hosted verification: [GitHub Actions run 40169210413](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40169210413) passed for implementation commit `e2bfec8cc64f1b3851c8ce67e68c519f6863583d`. Its fresh Ubuntu checkout and PostgreSQL 18 service passed migration 001 through 003, schema comparison, dependency validation, all 93 backend tests, clean npm installation, all 25 interface tests and the production build.

The upstream Starlette test-client adapter still emits its documented deprecation warning. Live browser visual inspection and browser end-to-end checks are not claimed. General stale-edit conflict detection, request deduplication, search/pagination, live synchronization, background delivery and deployment remain later milestones. Current loading is intentionally unpaginated. This is application history, not a tamper-proof audit log. Keep services local and the repository private.

## Windows commands

In PowerShell, run from the repository root:

```powershell
Set-Location C:\Dev\projects\portfolio\collaborative-issue-tracker
```

With `npm run db` already running, stop the old API before upgrading:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pytest -q
npm run test:ui
npm run build
```

Expected: `003 (head)`, no schema changes detected, passing tests and a successful build. Start the API in a separate terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Run `npm run dev` in another terminal and open http://127.0.0.1:5173/. With both services running, ` .\.venv\Scripts\python.exe -m scripts.http_check` should print its PASS line. Do not run second copies of already-running services.

## Walkthrough after delivery

1. Sign in as an Owner. Open Members, enter a second fictional username, and create an invitation. Copy the code before closing; raw codes cannot be retrieved later. Revoke and replace if lost.
2. In Chrome Incognito, register/sign in with that exact username. Choose Join workspace and paste the code. Reusing the code must fail. Separate browser profiles isolate sessions; two ordinary tabs share cookies.
3. As Owner, create a project and issue and assign it to the Member. Switch to Board view, move it to In progress, then return to List view. Reopen the editor and inspect status, priority and assignment.
4. As Member, add a comment. As Owner, inspect the discussion; the other author's edit/delete controls are absent. As Member, edit and delete your comment and inspect its activity events.
5. As Owner, inspect Project activity. Remove the Member after confirming. The issue becomes unassigned; the Member's next workspace request fails. Their earlier history remains.
6. Try to demote/remove the only Owner. The error must explain that at least one Owner is required. If testing role transfer, promote the other account first.
7. Reload to confirm saved state. Discuss the request, permission check, transaction and resulting database rows before beginning milestone 9.
