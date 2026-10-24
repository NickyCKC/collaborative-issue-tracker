# 003: reject deletion of a project that still contains issues

## Problem

A short cascading delete implementation could silently erase a project's work.

## Alternatives and choice

- Cascading deletion is convenient but broadens destructive behavior.
- Soft deletion permits recovery but introduces archive/filter semantics beyond this milestone.
- Restrict deletion until the project is empty: choose this simple, explicit rule.

Enforce the rule with a PostgreSQL foreign key rather than just a separate API pre-check. Return 409 with an actionable explanation. Require confirmation for issue deletion in the interface.

## Evidence and limits

The integration suite checks that failed project deletion preserves both project and issue, then succeeds after issue removal. PostgreSQL prevents a concurrent insert from leaving an orphan. This is not general concurrency control: simultaneous edits and duplicate create requests remain milestone 10. Deletions are permanent; recovery is not implemented.
