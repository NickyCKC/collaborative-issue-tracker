# 014: Real-browser workflows and isolated fictional demonstration

Problem: jsdom interface tests cannot prove native dialog focus behavior, real layout or end-to-end browser requests.

Alternatives: only manual inspection, only existing simulated-browser tests, or a small Playwright suite plus screenshot review. Choose five sequential workflows in real Chrome locally and Chromium in CI, using a fresh database and fake accounts. Keep unit/integration tests for detailed edge cases. Axe checks selected WCAG A/AA rules; keyboard checks exercise dialog focus and Escape return. Fix observed contrast and focus defects rather than weakening checks.

Provide an atomic demo seed with three projects and 31 fictional issues. Refuse existing usernames instead of overwriting accounts. Use an environment-supplied password rather than a published default. Document the system architecture and a reproducible walkthrough.

Evidence: [browser report](../browser-verification.json), five passing real-browser workflows and reviewed desktop/narrow screenshots. Checks include registration/recovery, actual pagination, conflict drafts, comments, notifications, role controls, contrast, overflow and focus.

Limitations: one Chromium browser family and two viewport sizes, no physical mobile or screen-reader certification. Automated scans do not establish full accessibility conformance. Screenshots and raw traces remain ignored rather than exposing test credentials in published artifacts.
