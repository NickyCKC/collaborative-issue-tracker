# 014: Real-browser workflows and isolated fictional demonstration

Problem: jsdom interface tests cannot prove native dialog focus behavior, real layout or end-to-end browser requests.

Alternatives: only manual inspection, only existing simulated-browser tests, or a small Playwright suite plus screenshot review. Choose five sequential workflows in real Chrome locally and Chromium in CI, using a fresh database and fake accounts. Keep unit/integration tests for detailed edge cases. Axe checks selected WCAG A/AA rules; keyboard checks exercise dialog focus and Escape return. Fix observed contrast and focus defects rather than weakening checks.

Provide an atomic demo seed with three projects and 31 fictional issues. Refuse existing usernames instead of overwriting accounts. Use an environment-supplied password rather than a published default. Document the system architecture and a reproducible walkthrough.

Evidence: [browser report](../browser-verification.json), five passing real-browser workflows and reviewed desktop/narrow screenshots. Checks include registration/recovery, actual pagination, conflict drafts, comments, notifications, role controls, contrast, overflow and focus.

Limitations: one Chromium browser family and two viewport sizes, no physical mobile or screen-reader certification. Automated scans do not establish full accessibility conformance. Screenshots and raw traces remain ignored rather than exposing test credentials in published artifacts.

Walkthrough follow-up: a narrow list squeezed issue titles while metadata occupied the same row. A grid now reserves the title's row and wraps metadata underneath at widths up to 850px. Search controls stack at those widths; label margins also align the desktop Search button. The existing browser workflow now checks usable title width, no page overflow and Search below its input at 320, 390, 561, 640 and 850px. The added check failed before the fix (77px title space at 320px) and passed afterward. Reviewed 390px row/filter screenshots confirm readable titles and stacked controls. This expands layout coverage; accessibility scans still cover selected states only.

A subsequent screenshot identified a separate board-card defect above the 850px breakpoint: the shared `.issue-copy` flex layout placed ID/priority, title and assignee side by side, squeezing titles into single-letter lines. Board cards now use a vertical grid at every width, with wrapping for long text. The regression check failed at 851px before the change and now verifies that every card gives metadata, title and assignee separate full-width rows at 320/390/561/640/850/851/1024/1440px. The built frontend and five browser workflows pass locally; a reviewed board-card screenshot confirms the stacked presentation.
