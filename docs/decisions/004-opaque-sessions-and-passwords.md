# 004: Argon2id passwords and opaque database sessions

## Problem

Identify users, preserve sign-in across requests/restarts, and revoke expired/logged-out sessions with a small understandable implementation.

## Alternatives and choice

- Browser-local tokens are readable by JavaScript and require careful storage controls.
- JWTs avoid a session lookup but add signing, token lifetime, and revocation decisions that this application does not need.
- A maintained password-hashing library plus opaque cookie sessions directly supports database-backed revocation.

Use argon2-cffi's high-level Argon2id defaults. Generate a 256-bit random session token, store only its SHA-256 hash, and use an HttpOnly/SameSite cookie. Sessions have a fixed eight-hour expiry. Store a separate per-session CSRF value, validate it on writes, check browser Origins, and avoid caching API responses. Login rotates the browser's presented session; logout removes it. No custom password hashing or client-side credential persistence.

## Evidence and limits

Tests check hashing, cookie attributes, generic failed-login responses, validation redaction, rotation, missing/expired sessions, logout replay, cross-origin requests, CSRF mismatch, and operator recovery revocation. Real HTTP checks and a new-process session-persistence check supplement integration tests. HTTP loopback development requires a non-Secure cookie; future HTTPS must enable Secure. Public abuse controls and self-service recovery remain deployment gates. No comprehensive security certification is claimed.

References: [Argon2 API](https://argon2-cffi.readthedocs.io/en/stable/howto.html), OWASP [sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) and [CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).
