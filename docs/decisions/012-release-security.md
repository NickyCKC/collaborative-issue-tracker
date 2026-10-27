# 012: One release package with explicit production gates

Problem: a local development server does not provide repeatable deployment, public HTTPS configuration, abuse controls or user-owned account recovery.

Alternatives: separate paid API/worker services; a JavaScript-only hosting rewrite; or one container with a supervised Python API and worker plus external PostgreSQL. Choose the container to preserve tested transactions and keep free hosting possible. Both children stop when one fails, so a host can restart the release. Migrations finish before serving traffic. Static frontend assets use the same origin as the API.

Production fails closed on missing HTTPS origin, database or rate-limit secret. PostgreSQL-backed fixed windows survive process restarts; explicit proxy trust prevents arbitrary forwarded addresses being accepted. Saved one-use recovery codes avoid an email provider; recovery rotates the code and revokes sessions. Bounded bodies/hashing, browser headers, sanitized errors and logs reduce exposure.

Evidence: 12 additional production/security tests cover configuration, shared limits, proxy handling, recovery races/revocation, headers, body limits and readiness. A local production HTTPS release verifies secure cookies and persistence. Actual container and cloud verification are separate gates.

Limitations: no denial-of-service guarantee, automated identity verification or independent worker scaling. Free hosting can sleep. No payment methods, paid resources or chargeable overages are authorized. Hosting accounts and public verification remain pending. See [operations](../operations.md).
