# Milestone 1: application design

This document preserves the original milestone 1–3 design. Current accounts, scoped routes, permissions, and migration behavior are documented in [accounts-and-workspaces.md](accounts-and-workspaces.md).

## Problem and users

A team needs a shared place to describe work, track its status, and discuss progress. An issue is a bug, feature request, or task. The initial implementation provides the smallest complete project/issue flow; team capabilities are deliberately staged.

Priority order: correct and secure behavior, readable code, then brevity. Favor explicit functions and established libraries over generic abstractions.

## User journeys

Current local flow:

1. Open the development workspace. An empty database shows a first-project action.
2. Create a project with a name and optional description.
3. Create an issue with a title, optional description, status, and priority.
4. Open the issue, edit it, save, and verify it after a refresh.
5. Edit the project. Delete an issue after confirmation.
6. Delete the project only when it contains no issues.

Later team flow: register/sign in, create a workspace, invite members, create projects, assign issues, comment, inspect activity, and receive notifications. These capabilities must not be claimed for milestones 1–3.

## Screen sketches

```text
+----------------------+--------------------------------------------+
| Issue Tracker        | Development workspace / Selected project   |
| Development workspace+--------------------------------------------+
| Projects         [+] | PROJECT OVERVIEW                           |
|   Website launch     | Project name               [Edit] [Delete] |
|   API improvements   | Description                                |
|                      | [Total] [In progress] [Completed]          |
|                      | All issues                     [+ New issue]|
|                      | ISS-1  Title          [Status] [Priority]  |
|                      | ISS-2  Title          [Status] [Priority]  |
+----------------------+--------------------------------------------+
```

Project editor: name, description, cancel, save. Issue editor: title, description, status, priority, timestamps, cancel, save. A separate confirmation dialog precedes deletion. Narrow screens stack navigation above the main content. Empty/loading/error states are part of the design.

## Initial data model

```mermaid
erDiagram
    WORKSPACE ||--o{ PROJECT : contains
    PROJECT ||--o{ ISSUE : contains
    WORKSPACE {
        integer id PK
        string name
    }
    PROJECT {
        integer id PK
        integer workspace_id FK
        string name
        text description
        timestamp created_at
    }
    ISSUE {
        integer id PK
        integer project_id FK
        string title
        text description
        string status
        string priority
        timestamp created_at
        timestamp updated_at
    }
```

A **foreign key** requires a referenced record to exist. Database foreign keys enforce workspace/project/issue relationships. A future migration will add accounts and workspace memberships; they are not speculative empty tables now.

## Rules

- One development workspace is inserted by migration; API clients cannot choose a workspace yet.
- Project names: 1–80 characters after trimming surrounding whitespace.
- Issue titles: 1–160 characters after trimming; descriptions: at most 5,000 characters.
- Status: `todo`, `in_progress`, or `done`. All changes among these are allowed at this stage.
- Priority: `low`, `medium`, or `high`.
- Names need not be unique. Identity is the numeric ID, not display text.
- The initial API uses full replacement (`PUT`) for edits, not partial updates.
- Issue routes include the project ID; an issue from a different project returns 404.
- Project deletion is restricted while issues remain. Issue deletion is permanent and confirmed in the interface.
- Timestamps are timezone-aware; API serializes UTC and the interface displays local time.
- Project list is oldest first; issues are newest first. Pagination is milestone 9.
- No concurrent-edit conflict detection or duplicate-request guarantee is claimed before milestone 10.

## Architecture

Browser → React/Vite development server → `/api` proxy → FastAPI → SQLAlchemy/psycopg → PostgreSQL.

**SQLAlchemy** maps Python objects and queries to database operations. **psycopg** is the PostgreSQL driver. **Alembic** records and applies schema migrations. There is one backend application, no repository/service layer, no message broker, and no deployed hosting at this stage.

## Initial API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Check API/database connection |
| GET | `/api/workspace` | Current local workspace |
| GET / POST | `/api/projects` | List / create projects |
| GET / PUT / DELETE | `/api/projects/{project_id}` | View / replace / delete project |
| GET / POST | `/api/projects/{project_id}/issues` | List / create project issues |
| GET / PUT / DELETE | `/api/projects/{project_id}/issues/{issue_id}` | View / replace / delete issue |

Responses: 201 for creation, 204 for deletion, 404 for missing/wrong-project records, 409 for nonempty-project deletion, 422 for invalid request fields. All operations are local and unauthenticated until later milestones.

## Milestone boundaries

No login, workspace isolation between users, invitations, assignment, comments, board, search, notifications, deployment, or production-readiness claims. The current list demonstrates the initial workflow; milestone 7 adds assignment and a board.
