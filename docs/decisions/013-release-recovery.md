# 013: Measure full requests and rehearse restoration

Problem: query timings and unit tests do not establish full-request behavior or a usable backup.

Alternatives: reuse isolated query measurements; claim a target without measurement; or run a reproducible mixed workload and real PostgreSQL archive restoration. Choose the third. Four authenticated clients send 200 HTTPS requests against 10,031 fictional issues, including reads, filtered pages, issue creation and comments. Record counts, unexpected statuses, median and tail times with conditions, without inventing a production service-level objective.

Use native custom-format pg_dump/pg_restore rather than application JSON exports, which can omit sequences or schema. Restore only into an empty, specially named target. Compare every table and sequence before revoking restored sessions/recovery codes; then verify login, retry keys, pending notification delivery and fresh inserts. Test a process restart and invalid release configuration independently.

Evidence: [measured release report](../release-verification.json), the runnable verification script, and guarded restore/demo tests. Matching fingerprints verify database contents in the drill, not recovery from every possible corruption or infrastructure failure.

Limitations: one-machine workload with warm sessions/connections, accelerated worker polling, no cloud cold-start or long soak test. Local archives are not scheduled off-machine backups. A real cutover requires reconciling post-backup password/membership/invitation changes. No measured recovery-time/data-loss guarantee is claimed.
