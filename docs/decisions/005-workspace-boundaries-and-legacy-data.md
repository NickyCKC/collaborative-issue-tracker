# 005: check membership on every request and leave old data unclaimed

## Problem

Replace the unauthenticated development workspace without exposing its records or allowing users to access another team's projects/issues.

## Alternatives and choice

- Automatically assigning workspace 1 to the first registrant is short but grants old data based on registration timing.
- Treating numeric IDs or hidden interface controls as access protection leaves direct API bypasses.
- A separate general policy engine is unnecessary for two roles.

Preserve old data without automatically assigning it. Use a membership table with a unique workspace/user pair and an Owner/Member constraint. Workspace creation inserts its first Owner in the same transaction. Query projects through membership and check Owner privileges for workspace rename/project management; Members can work on issues. Recheck membership from the database on each request. Outsiders receive 404 without record details.

Local operator tools may explicitly claim the unowned legacy workspace or provision a demo Member. They require database access, expose no public endpoint, and do not implement invitations, role changes, or member removal.

## Evidence and limits

Tests cover outsider reads/writes across all resource routes, Member capabilities and restrictions, forged role fields, live membership rechecks, sequence advancement, explicit legacy claims, and idempotent local provisioning. The migration preserved existing rows against a pre-migration local snapshot. Invitations and user-facing membership management remain milestone 6. Conflict detection for simultaneous edits is still milestone 10.
