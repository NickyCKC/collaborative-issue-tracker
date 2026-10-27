# Architecture and demonstration

```mermaid
flowchart LR
    B[Browser: React and TypeScript] -->|HTTPS and JSON| A[FastAPI: sessions, permissions, validation]
    A -->|Transactions| D[(PostgreSQL)]
    W[Separate notification worker] -->|Claim jobs, check access, save inbox| D
    S[Release supervisor] --> A
    S --> W
```

In development, Vite serves the browser interface on port 5173 and forwards `/api` to FastAPI on port 8000. PostgreSQL listens on 55432 using the local runner. In a built release, FastAPI also serves the compiled interface, so the browser uses one origin. The worker needs no public port. Planned free hosting puts both processes in one container; PostgreSQL remains a separate service. No cloud service is deployed yet.

The database stores users, hashed session tokens, workspaces, memberships, projects, issues, comments, activity, retry keys, notification jobs/inbox receipts, authentication counters and worker heartbeats. API permissions use current membership for each request. Versions reject stale writes; durable retry keys protect issue/comment creation. A write, its activity and its notification jobs commit together. The worker locks claimed work, rechecks recipient access and uses unique receipts to prevent duplicate effects.

Tradeoffs: explicit refresh instead of live updates; PostgreSQL jobs instead of a message broker; one API instead of microservices; saved recovery codes instead of email. These keep operation small, with limits: no instant synchronization, no email/push notifications, no independent worker scaling on the free host, and no account recovery if both credentials and recovery code are lost without operator help.

## Clean setup and fictional demo

Follow the root README's Windows setup on a clean checkout: install Python/npm dependencies, start the database, apply migration 007, start the API, Vite and worker. All accounts/workspaces are initially empty. The release check separately proves fresh migration and process startup in disposable databases; it does not replace installing the stated prerequisites.

To add a fictional demonstration without changing existing accounts, run from the root in PowerShell:

```powershell
$demoSecret = Read-Host 'Choose a unique demo password (12-128 characters)' -AsSecureString
$env:DEMO_PASSWORD = [System.Net.NetworkCredential]::new('', $demoSecret).Password
.\.venv\Scripts\python.exe -m scripts.seed_demo
Remove-Item Env:DEMO_PASSWORD
Remove-Variable demoSecret
```

Expected: three projects, 31 issues and Owner/Member accounts. Sign in as `demo_owner` or `demo_member` with the password you chose. Do not publish a shared password or use real customer/payment data. If those usernames already exist, the script refuses the entire transaction. To create another independent demo use `--prefix showcase`; accounts become `showcase_owner` and `showcase_member`. Generate a recovery code in the UI if desired.

Walkthrough:

1. Sign in as Owner. Open **Customer portal**, which contains 24 fictional issues. Browse its two pages, search a title and combine status/priority/assignee filters. Switch to Board; it shows the same current page, not the whole project.
2. Open a separate incognito browser as Member. Both accounts share the demo workspace. Owner controls are absent for the Member; direct API access is also checked.
3. Open one issue in both browsers. Save an Owner edit, then attempt a Member edit from the older version. The Member gets a conflict and retains the draft; explicitly reload before making another change.
4. Assign an issue to the other account. With the worker running, open that account's Notifications. Add a comment; confirm discussion, author-only controls and activity. As Owner inspect Notification delivery.
5. At a narrow viewport, use the list and board. Tab through the issue dialog, confirm focus stays inside, then Escape and confirm focus returns to its opener.
6. Sign out, reload, and confirm private records require sign-in. Demonstrate recovery only with an account/code you control; successful recovery revokes older sessions and replaces the code.

Automated browser checks exercise these workflows using disposable fictional accounts. Screenshots reviewed at 1440x960 and 390x844 showed readable layout and no page-wide horizontal overflow; the narrow project navigation intentionally scrolls horizontally. Axe reported no violations in the selected login, recovery, desktop and narrow board states. These checks do not establish complete WCAG conformance or support across physical devices, browsers, screen readers and all application states.
