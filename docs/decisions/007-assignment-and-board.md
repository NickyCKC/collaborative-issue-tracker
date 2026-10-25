# 007 - One issue record for list and board

Problem: assignment must stay inside the workspace and both views must agree after edits.

Alternatives: duplicate board records, a drag-and-drop dependency, or group the existing issue list by status. Choose one issue table, a nullable user foreign key, a current-membership check in the API, and three board columns derived from the same returned records. Accessible select controls move cards. The form and board submit all editable fields, preserving description, priority and assignment when status changes.

Member removal clears that person's assignments in the same transaction and keeps their comments/history. The workspace lock covers assignment validation and removal, preventing an API race that leaves an assignment to a removed member. A foreign key alone cannot express current membership without duplicating the workspace relationship.

Verification: PostgreSQL tests reject malformed and nonmember assignees and check removal/unassignment. Interface tests assign an issue, move it to Done on the board, and switch back to the list with the assignment and priority preserved. API checks through the real frontend proxy verify durable assignment changes.

Limitations: direct operator SQL can bypass application membership rules. Multiple users do not receive live updates; refresh retrieves changes. Stale whole-record edits can overwrite newer edits until milestone 10 adds conflict detection. No drag-and-drop or search is included.
