# 008 - Author-owned comments and atomic history

Problem: team discussion needs clear editing rights and a trustworthy record of changes.

Alternatives: owner-moderated edits, asynchronous history writes, or author-owned comments with history in the same transaction. Choose author-only edits/deletion, including when the other person is an Owner. Comments are plain text, trimmed and limited to 5,000 characters. React renders text without interpreting markup.

Atomic means the change and its history either both commit or both roll back. Issue create/update/delete, comment create/update/delete and removal-driven unassignment append activity in the same PostgreSQL transaction. No-op updates create no event. Update events contain changed fields and before/after values. Comment events reference the comment ID without retaining earlier/deleted comment bodies. Activity has no public mutation endpoint.

Deleting an issue deletes its comments, but retains its original issue number and events in project history. Deleting the empty project makes that history inaccessible through the application. The migration labels existing issues as imported with an unknown actor; it cannot reconstruct earlier changes.

Verification: API tests cover author restrictions, boundaries, no-op updates, diff content and retained deletion history. Injected history failures verify rollback of an already-flushed issue change and comment. Interface tests exercise literal text, author controls, edit/delete confirmation and failed-save text retention.

Limitations: history is an application record, not a tamper-proof compliance audit. Operators can alter database contents. It currently records issue/comment changes, not every account, project or membership action. Loading is unpaginated until milestone 9.
