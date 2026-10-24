# 001: one small application with explicit operations

## Problem

Establish an issue tracker that is understandable and correct while avoiding unnecessary code.

## Alternatives and choice

- A full-stack framework would reduce some wiring but depart from the agreed React/FastAPI stack.
- Generic repository/service layers add indirection before there is logic to share.
- A single HTML file would be shorter but omit the agreed frontend and typed application structure.

Use React/TypeScript, FastAPI, PostgreSQL, SQLAlchemy, and Alembic. Keep API operations in one module and database tables, validation, and connection setup in separate small files. Share only the request helper and native-dialog form shell on the frontend. Do not introduce a global state library or routing library for one screen.

## Evidence and limits

The first workflow needs three tables and direct create/read/update/delete operations. API integration tests, UI interaction tests, TypeScript checks, and a production build verify this stage. The structure can change when actual complexity warrants it. No multi-user security exists before the account/workspace milestones. Vite handles TSX directly; a React transformation plugin is unnecessary for this initial build.
