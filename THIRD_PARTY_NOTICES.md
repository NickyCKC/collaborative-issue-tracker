# Third-party dependencies and sources

Application source is original. No complete issue-tracker template or external application code was copied. Dependency installation does not transfer ownership or remove license conditions.

| Dependency | Role | License/source |
| --- | --- | --- |
| React / React DOM | Interface | MIT; https://github.com/facebook/react |
| TypeScript | Type checking | Apache-2.0; https://github.com/microsoft/TypeScript |
| Vite | Development server/build | MIT; https://github.com/vitejs/vite |
| Vitest / Testing Library / jsdom | Interface verification | MIT; original notices remain in packages |
| Playwright / @playwright/test | Real-browser verification | Apache-2.0; https://github.com/microsoft/playwright; installed LICENSE/NOTICE files retained |
| axe-core / @axe-core/playwright | Selected accessibility scans | MPL-2.0; https://github.com/dequelabs/axe-core and https://github.com/dequelabs/axe-core-npm; installed licenses retained, source unmodified |
| FastAPI | API | MIT; https://github.com/fastapi/fastapi |
| Uvicorn | HTTP server | BSD-3-Clause; https://github.com/encode/uvicorn |
| SQLAlchemy | Database mapping | MIT; https://github.com/sqlalchemy/sqlalchemy |
| Alembic | Schema migrations | MIT; https://github.com/sqlalchemy/alembic |
| psycopg | PostgreSQL driver | LGPL-3.0; https://www.psycopg.org/ |
| argon2-cffi / bindings | Password hashing | MIT; https://github.com/hynek/argon2-cffi; bundled Argon2 and binding notices remain in packages |
| PostgreSQL | Database | PostgreSQL License; https://www.postgresql.org/about/licence/ |
| embedded-postgres | Development runner | MIT; https://github.com/leinelissen/embedded-postgres |
| embedded PostgreSQL distribution | Development binaries | Packager and bundled-library notices apply; https://github.com/zonkyio/embedded-postgres-binaries |
| pytest / HTTPX | API verification | MIT / BSD-3-Clause; original notices remain in packages |

This is an attribution summary, not a replacement for full dependency licenses. Exact JavaScript dependencies are in package-lock.json; Python versions are in requirements.txt. Keep installed license/NOTICE files if redistributing dependency code or binaries. Runtime folders, database binaries, dependencies, and built bundles are excluded from Git. Review transitive dependencies and notices again before distribution or publication.

Design references consulted: official FastAPI relational-database documentation, Vite guide, and embedded-postgres usage documentation. The React interface uses system fonts; no remote font, image, or icon assets are required.

Accounts/session design also consulted the [argon2-cffi high-level API](https://argon2-cffi.readthedocs.io/en/stable/howto.html) and OWASP [session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) / [CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) guidance. Those references do not constitute a security certification or supply application code.
