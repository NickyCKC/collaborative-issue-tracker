# Milestones 4–5: accounts and workspace permissions

An account identifies a person. A workspace groups a team's projects. A membership connects an account to a workspace and assigns a role. This stage implements these boundaries; invitations and membership management remain milestone 6.

## Try the application

Use the [README setup](../README.md) to start PostgreSQL, apply migration 002, and run the API and interface. All PowerShell commands below run from:

```powershell
Set-Location C:\Dev\projects\portfolio\collaborative-issue-tracker
```

1. Open http://127.0.0.1:5173/ and choose **Create an account**.
2. Register a username (3–32 ASCII letters/numbers/underscores) and a unique password (12–128 characters). Usernames normalize to lowercase; passwords are not trimmed.
3. Create a workspace such as **Product team**. You become its Owner.
4. Create a project and an issue. Edit the issue and refresh. The session and records persist.
5. Create a second workspace and switch between them. Each lists only its own projects.
6. Sign out. Create a second account with a different username. It sees no workspaces belonging to the first account. A copied workspace/project URL does not grant access.

For two simultaneously signed-in accounts, use separate browser profiles or a normal and private window. Tabs in the same profile share a session cookie.

## Role rules

| Action inside a workspace | Owner | Member | Unrelated account |
| --- | --- | --- | --- |
| View workspace, directory, projects, and issues | Yes | Yes | No |
| Rename workspace | Yes | No | No |
| Create/edit/delete projects | Yes | No | No |
| Create/edit/delete issues | Yes | Yes | No |
| Invite/remove users or change roles through the app | Not implemented | Not implemented | No |

Members can edit any issue in their workspace at this stage; issue-author restrictions are not claimed. Owners must still empty a project before deleting it. Workspace deletion is not implemented.

Every backend route checks the current database membership, not a role supplied by the browser or stored in a stale login token. Outsider reads and writes return 404 without record contents; a Member attempting an Owner action returns 403. The interface hides Owner controls for Members, but the backend is the enforcement boundary.

## Demonstrate a Member before invitations exist

A trusted local operator with database access can provision a Member for the walkthrough. This is a development tool, not a public endpoint or a substitute for milestone 6.

1. Register both accounts in the interface.
2. As the Owner, create a workspace. Its ID is the `id` in the `/api/workspaces` response (visible in browser developer tools or `/api/docs`).
3. Substitute that ID and the second account's username:

```powershell
.\.venv\Scripts\python.exe -m scripts.local_membership 2 second_user
```

Expected: `Local membership ready: workspace 2, role member.` Refresh the second account's page. It can read projects and edit issues but cannot create projects or rename the workspace. **Members** displays the directory and roles. Repeating the command does not duplicate membership or downgrade an Owner.

## Existing milestone-3 data

Migration 002 retains workspace 1, its projects, and issues. It creates no memberships for that workspace. Registration never claims those records automatically. A local operator can explicitly assign the unclaimed workspace to an existing registered username:

```powershell
.\.venv\Scripts\python.exe -m scripts.local_membership 1 your_registered_username --claim-legacy
```

Expected: role `owner`; refresh to see the legacy workspace. The command refuses to overwrite existing membership or claim another workspace. It locks the workspace during assignment to prevent competing operator claims.

Before applying the migration on the current development machine, a local database snapshot named `issue_tracker_before_m4` was created on the same PostgreSQL server. Original workspace/project/issue records were compared with it after migration and matched. This is local preservation evidence, not an off-machine backup or a production restore exercise. The snapshot and database credentials are not committed.

## How sign-in works

1. The backend hashes a new password using the maintained Argon2id library. It never stores the original password.
2. Registration or successful login creates a random session token. Only its SHA-256 hash, user ID, expiry, and separate request-forgery token are stored in PostgreSQL.
3. The browser receives the opaque session token in an `HttpOnly`, `SameSite=Strict` cookie scoped to `/api`. JavaScript cannot read that authentication cookie. The application does not store credentials or session tokens in localStorage.
4. `/api/auth/me` checks the session and restores the signed-in interface after refresh. Sessions expire after an absolute eight hours; browsing does not extend the deadline.
5. Each protected request checks expiry. Logout deletes that session in PostgreSQL and clears its cookie; replaying the old cookie fails. A new login replaces the existing session presented by that browser. Other separately signed-in browsers are not logged out by ordinary logout.
6. A separate per-session **CSRF token** is returned to the interface and sent as `X-CSRF-Token` on writes. This prevents another website from causing authenticated changes using the browser's cookies. Browser write requests also undergo Origin checks. Password inputs are removed from validation error responses, and API responses use `Cache-Control: no-store`.

The local HTTP cookie cannot use the HTTPS-only `Secure` attribute. `COOKIE_SECURE=true` enables it for future HTTPS hosting; this alone does not make deployment ready.

## Account recovery

Only a trusted local operator can reset a local password at this stage:

```powershell
.\.venv\Scripts\python.exe -m scripts.reset_local_password your_registered_username
```

The command prompts twice without echoing the password. Expected: `Password reset. All existing sessions for this account are revoked.` Do not place passwords in command arguments, project files, screenshots, or Git. There is no public forgot-password endpoint, verified email, or self-service identity recovery.

## API changes

- `/api/auth/register`, `/api/auth/login`, `/api/auth/me`, `/api/auth/logout` manage identity/session.
- `GET/POST /api/workspaces` lists memberships / creates a workspace and Owner atomically.
- `GET/PUT /api/workspaces/{id}` reads / renames a workspace.
- `GET /api/workspaces/{id}/members` returns its directory.
- `GET/POST /api/workspaces/{id}/projects` replaces the old global project-list/create routes.
- Existing `/api/projects/{id}` and nested issue routes now check membership and role.
- The old `/api/workspace` and global `/api/projects` endpoints are removed; there is no unauthenticated compatibility bypass.
- `/api/health` remains public for local connection checks. API documentation is not an access-control bypass.

## Scope and public-access gate

Keep this version bound to loopback. Registration is open locally, but public registration/login rate limiting, account verification, self-service recovery, deployment TLS/proxy configuration, and external security review are not established. These must be resolved before unrestricted public access. Tests establish specific behaviors, not comprehensive security or production readiness.

No invitations, role-change endpoint, member-removal endpoint, account deletion, issue assignment, comments, or notifications were added. Stop after milestone 5 for the walkthrough.
