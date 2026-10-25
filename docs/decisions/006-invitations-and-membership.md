# 006 - Invitations and membership changes

Problem: owners need to share a private workspace without weakening its access boundary or leaving it without an owner.

Alternatives: email delivery, reusable public join links, or username-bound one-use codes. Choose 48-hour username-bound codes, delivered manually. This needs no email provider or delivery worker at this stage. An invite can be issued before the account exists. Acceptance grants Member access; only an existing Owner can promote an account. The raw random code is returned once and submitted in a POST body; only its SHA-256 digest is stored. Lost codes must be revoked and replaced. Acceptance, revocation, and removal all check current membership, expiry and use state.

A PostgreSQL row lock on the workspace serializes membership-sensitive writes: another writer waits until the current transaction finishes. This prevents two owners simultaneously removing/demoting themselves and leaving no owner. Owner-only project changes and issue/comment writes use the same lock so member removal cannot race a new assignment or contribution. It is deliberately coarse and local in scope. It does not provide version-based stale-edit detection or retry deduplication; those remain milestone 10.

Verification: real PostgreSQL API tests cover one-use/expired/revoked/wrong-account invitations, Owner/Member/outsider boundaries, role changes and removal. Independent committed connections exercise simultaneous owner demotion and removal. Existing sessions lose workspace access on their next request after removal.

Limitations: usernames identify local accounts, not verified real-world people. No email delivery, verified-email identity or public abuse prevention is claimed. Keep this application local.
