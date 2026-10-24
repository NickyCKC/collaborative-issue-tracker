# Verification record

Recorded on October 24, 2026 (Asia/Singapore). Local checks verify the milestone 1–3 implementation. Hosted checks are pending the first private GitHub push.

## Observed results

| Check | Result and scope |
| --- | --- |
| API integration suite | **22 passed**, against real PostgreSQL; project/issue lifecycle, invalid fields and IDs, wrong-project access, nonempty-project deletion, and direct database constraints |
| Interface interaction suite | **8 passed**, using Testing Library and jsdom; initial view, empty-workspace creation, project editing, issue creation/edit/deletion, project-deletion guard, and request/save errors |
| TypeScript and production build | `npm run build` passed; production assets generated locally, excluded from Git |
| Migration application | Initial migration applied to development and dedicated test databases; repeat upgrade is a no-op |
| Model/schema comparison | `alembic check`: no new upgrade operations detected |
| Python dependency check | `pip check`: no broken requirements |
| JavaScript dependency audit | `npm audit`: zero known vulnerabilities at the time checked; this is not an application security certification |
| Real HTTP path | `scripts/http_check.py` passed through Vite `/api` proxy to FastAPI/PostgreSQL: served HTML, health, project/issue create/read/edit/delete, and 409 deletion guard |
| Process restart persistence | Created a temporary project and issue, stopped the original API process, started a new one, and retrieved the same records/status/priority through the frontend proxy; removed only those temporary records afterward |
| Source hygiene | Runtime database/credentials, virtual environment, dependency folders, and frontend build output confirmed ignored |

Local environment: Windows x64, Python 3.13.14, Node 22.14.0, React 19.3.1, Vite 8.3.5, Vitest 4.1.12. Python dependencies are pinned in requirements.txt; JavaScript dependencies are locked in package-lock.json. Initial dependency installation encountered an npm 11.2 dependency-resolution bug; npm 11.21.1 completed installation. A compatible Vitest patch removed two reported development-dependency advisories before delivery.

The Python suite emits one upstream Starlette deprecation warning about its HTTPX test-client adapter. All checks pass; migration to that adapter's replacement is future dependency maintenance, not a hidden failed test.

## Current limitations

- Local, unauthenticated single-workspace development only. No production deployment.
- No users, permissions, invitations, assignment, comments, board, search, pagination, or background notifications.
- No duplicate-request guarantee or simultaneous-edit conflict handling yet.
- Browser automation stopped because the tool could not confidently determine the Chrome URL on Windows. No live screenshot, visual QA, or real-browser interaction pass is claimed. Interface interaction tests run in jsdom.
- Hosted checks and clean-checkout results must be explicitly recorded before being claimed. Local build output has not been publicly deployed.
