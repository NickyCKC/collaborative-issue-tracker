# Working instructions

- Build the collaborative issue tracker in the order recorded in `MILESTONES.md`.
- Priority: correct and secure behavior, readable code, then brevity. Prefer the smallest maintainable implementation, not the fewest lines.
- Explain each milestone before implementing it. Define unfamiliar terms plainly.
- Use one FastAPI application, React with TypeScript, and PostgreSQL. Add tools only when a requirement needs them.
- Avoid generic repositories, service layers, unnecessary abstractions, and unrelated features.
- Save concise significant decisions in `docs/decisions/` with alternatives, reasons, verification, and limitations.
- Verify meaningful workflows and failure cases. Update the milestone checklist using observed results, not intent.
- Provide Windows PowerShell setup commands, their working directory, and expected results.
- Milestones 12-14 are authorized. Implement and verify the production security gates before exposing the application publicly. Resolve hosting access and costs before creating paid services.
- Hosting must remain free. Do not add payment methods, create paid resources or enable chargeable overages.
- Do not include personal background, credentials, database files, raw logs, dependency folders, or generated bundles in Git.
- Keep the GitHub repository private unless publication is explicitly requested.
- Commit coherent verified changes and push at authorized milestones/session end.
