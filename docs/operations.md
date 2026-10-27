# Release, monitoring and recovery

Run the PowerShell commands below from the repository root. The application remains local; no public service has been created. Public deployment is deferred at the user's request as of October 28, 2026. The hosting instructions below are a future plan, not authorization to create services. If resumed, hosting must cost $0 and must not require a payment method or enable paid overages.

## Run the built application locally

Keep the database running with `npm run db`. Stop the old backend and worker with Ctrl+C, then:

```powershell
npm ci
npm run build
.\.venv\Scripts\python.exe -m scripts.serve --with-worker --migrate
```

Expected: migrations reach `007`, the worker starts, and the built interface is available at http://127.0.0.1:8000. This single command supervises two separate processes: the HTTP server and notification worker. It stops both if either exits. The normal development workflow on ports 5173 and 8000 remains available in the README.

This local command uses development cookies over HTTP. Production mode requires an HTTPS origin, an explicit database connection, secure cookies and a random authentication rate-limit secret. Missing settings stop startup. Never set production mode against the ordinary local HTTP walkthrough.

## Release package and free hosting plan

`Dockerfile` builds the frontend and packages Python, the API and worker in a non-root container. A container is a packaged application with its runtime dependencies. Base images are pinned by digest; Python dependencies and npm's lock file are pinned. Dependency updates still need deliberate verification. Migrations run before the application accepts requests, with a PostgreSQL advisory lock to serialize release migrations. Migration 007 is additive; future destructive migrations require a separate recovery plan.

`render.yaml` prepares one **Free** Render web service, with the worker as a child process. Its database must be supplied separately, for example a Neon Free database. The manifest does not provision a paid worker or database, and automatic deployment is off. It has not yet been applied to a hosting account.

The [Render Free documentation](https://render.com/docs/free) describes idle suspension after 15 minutes and expiring free Render databases. The [Neon plan documentation](https://neon.com/docs/introduction/plans) describes a free database with compute, storage and transfer quotas. These are provider limits, not capacity promises for this application; recheck them before deployment. Render can charge overages when a payment method is present. Use accounts with no payment method and suspension at the free limit; do not enable upgrades or paid overages. If a provider cannot guarantee this, leave deployment pending.

Remaining public-release steps:

1. Obtain access to free hosting accounts and confirm $0 service settings, no payment method and no chargeable overages.
2. Create an empty free PostgreSQL database. Use a direct, unpooled TLS connection for the initial single-instance setup so migration advisory locks keep the same database connection. Store its URL in the host's secret settings. Never commit it or paste it into documentation.
3. Deploy a reviewed commit using the Free manifest. Render supplies `RENDER_EXTERNAL_URL`; a different host needs `PUBLIC_ORIGIN=https://...`. Generate a stable `AUTH_RATE_SECRET` of at least 32 random characters. Set only the actual reverse proxy's trusted networks; verify the observed client address before enabling public registration.
4. Verify the actual public certificate, secure session cookie, rejected wrong origins, recovery flow, Owner/Member isolation, worker delivery, readiness and sanitized logs. Test restart/cold start at the host. Record the commit, URL and results without credentials.
5. Confirm free-tier sleep behavior. The worker sleeps with the web service; notifications remain queued until it wakes. Do not use artificial keepalive traffic. Do not claim always-on availability.

Public deployment remains a milestone-12 gate. Local TLS and container tests do not prove cloud proxy behavior or a public deployment. There is no staging/production cloud environment yet. Disposable local databases and CI provide isolated verification environments.

## Security and account recovery

Registration returns a one-use recovery code. Save it privately when the interface displays it; only its SHA-256 hash is stored. The code and a new password recover the account, revoke all its sessions and return a replacement code. Existing signed-in accounts can generate a code after confirming their password. Recovery has no email dependency. Losing both password and code requires an operator; never reset somebody's account without establishing ownership.

Production authentication limits are shared in PostgreSQL, rather than reset with each web process. Fixed windows limit registration, sign-in, recovery and code rotation; rejected attempts return HTTP 429 with `Retry-After`. Argon2 hashing concurrency and request body size are bounded. These controls limit ordinary abuse; they are not a denial-of-service guarantee. Rate counters currently retain one hashed row per observed scope/identity; monitor storage and prune inactive counters during maintenance. HMAC hashes reduce disclosure of usernames/IP addresses in that table; they do not make the data anonymous.

Production also restricts hosts/origins, disables interactive API documentation, requires secure cookies, and adds CSP/HSTS and other browser headers. CSP is a browser policy restricting which scripts and resources may load. HTTPS terminates at the hosting proxy in the intended cloud setup; the local release check terminates TLS in Uvicorn instead.

## Monitor and diagnose

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/live
Invoke-RestMethod http://127.0.0.1:8000/api/ready
```

Expected: `/live` returns `status: ok` when the API responds. `/ready` returns 200 only when the database responds, the schema matches the current migration and a worker heartbeat is at most 60 seconds old; otherwise it returns 503. An API can be alive while not ready. Readiness is an immediate signal, not an uptime history or external alerting service. A worker heartbeat proves recent polling, not that every job succeeded; Owners should inspect Notification delivery for failed jobs.

Production request logs include a generated request ID, method, path, status and duration. They omit query strings, request bodies, passwords and account records. Keep logs private and bounded at the host. Use the response `X-Request-ID` to correlate a failed request. Do not publish raw logs. A database outage, stale schema or stale worker heartbeat requires fixing the dependency and checking readiness again; repeated restarts do not repair bad data or configuration.

## Back up and restore safely

Install PostgreSQL client tools at least as new as the server. `pg_dump` creates an archive; `pg_restore` restores it. Set `PG_BIN` to the directory containing them if they are not on PATH. The locally verified server/client major version is 18. Tools acquired under `.local` are machine-specific and are not shipped in Git or the runtime image.

```powershell
$env:PG_BIN = 'C:\Program Files\PostgreSQL\18\bin'
.\.venv\Scripts\python.exe -m scripts.backup backup .local\backups\before-release.dump
```

Expected: `Backup completed`. Choose a new filename each time; existing archives are never overwritten. Backups contain private data and password hashes. Keep them outside Git, restrict access, and use encrypted private off-machine storage for real deployment. No scheduled or off-machine backup service is claimed.

For a restoration drill, first create a separate **empty** database named, for example, `tracker_manual_restore_test` on the same PostgreSQL server. Do not migrate it first. Then:

```powershell
.\.venv\Scripts\python.exe -m scripts.backup restore .local\backups\before-release.dump --database tracker_manual_restore_test
```

Expected: restore succeeds and reports session/recovery-code revocation. The command refuses nonempty targets and names not ending in `_restore_test`. It never restores over the working database. The CLI clears restored sessions, recovery codes and worker heartbeats so old access tokens cannot be resurrected.

A backup also contains the passwords, invitations and memberships from its creation time. Before any real cutover, reconcile security changes since backup, invalidate outdated invitations, and reset affected passwords or access. This is an operator responsibility, not something the restore tool can infer. Never expose an old backup as a replacement service without that review.

For release recovery: stop the bad release, preserve its database, restore into a new private target, revoke old access, verify records and notification state, and only then arrange a reviewed cutover. Reusing an older compatible image can recover a code-only failure; never blindly downgrade a migrated schema. Recovery can lose changes after the backup; no recovery-time or data-loss objective has been established.

## Repeat the release checks

With the local database running and dependencies/frontend built:

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_release
.\.venv\Scripts\python.exe -m scripts.browser_check
```

The first requires OpenSSL and PostgreSQL client tools. It creates isolated databases, verifies HTTPS, runs a four-client mixed workload on 10,031 fictional issues, tests process restart and rejected configuration, and compares all tables/sequences after backup restoration. It then revokes restored access and checks a pending job is delivered once and a new insert works. Expected: measured JSON and a `PASS` line. This is local evidence, not a production benchmark.

The second uses installed Chrome on Windows. For another supported Playwright browser, install it and configure `PLAYWRIGHT_CHANNEL` as described in the script. CI installs Chromium. Expected: five passed browser workflows, no unexpected/flaky tests, and a summary. Both scripts remove only their own randomly named scratch databases. Keys, dumps, screenshots and raw traces remain ignored under `.local`; reviewed aggregate summaries are in `docs/`.

GitHub Actions installs version-18 backup clients from the [official PostgreSQL Ubuntu repository](https://www.postgresql.org/download/linux/ubuntu/), then builds and runs the actual Linux container, including migration from an empty database, HTTPS, accounts, invitations and worker delivery. [Run 40537239172](https://github.com/NickyCKC/collaborative-issue-tracker/actions/runs/40537239172) passed all these checks; [reviewed aggregates](ci-verification.json) record the commit and scope. Docker is not required for ordinary Windows development. Public cloud verification remains pending.
