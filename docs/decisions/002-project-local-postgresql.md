# 002: real PostgreSQL without a global installation

## Problem

PostgreSQL and Docker were absent from the development machine, but PostgreSQL is part of the agreed stack and must be exercised, not simulated with SQLite.

## Alternatives and choice

- Installing a global Windows service changes machine-wide configuration.
- A hosted database adds account/network dependencies before deployment is needed.
- SQLite is simpler to start but would not verify PostgreSQL behavior.

Use the MIT-licensed [embedded-postgres](https://github.com/leinelissen/embedded-postgres) development runner for project-local PostgreSQL binaries. Bind it to loopback, generate a local password, keep data/credentials ignored, and create separate development/test databases. Also support an external PostgreSQL server via environment variables. Hosted checks use a PostgreSQL service directly.

## Evidence and limits

API tests run against PostgreSQL with per-test rollback. Migrations are explicit and model/schema differences are checked with Alembic. The runner package uses a prerelease version label and is a development convenience only, not the production deployment design. Dependencies retain their own licenses and platform requirements; see THIRD_PARTY_NOTICES.md. Never delete the data directory as a routine troubleshooting step.
