# Spec Plan: VS Code Surface Parity



**Status:** `built` · 2026-08-24 · `tasks/01`–`03` all done: sign-in/PAT session/status-bar count, approval inbox/actioning, in-flight runs, deep links, entry points beyond the palette

---

## Start here

The VS Code extension now shares the web session via a revocable PAT, showing a pending‑approval count in the status bar and an actionable inbox panel. It displays in‑flight runs, provides deep‑link handoff between web and IDE, and adds entry points beyond the command palette (status‑bar menu and SCM title). These surface‑parity features let developers see and act on shared platform state directly in the editor, without losing local‑only on‑demand checks. The implementation builds an HTTP client, session storage, and UI components while keeping the CLI as the execution engine.

---

## Review Notes

When picked up: check the two-mode seam. Any feature that silently requires sign-in — or any
code path that mutates the working tree without going through the API — is the regression.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D4 | **The inbox panel is a Webview**, not a native tree view — it reuses `vscode_extension/src/markdown.ts` (already built, dependency‑free) to render approval artifacts (patches, specs) properly. A tree view cannot show enough of an artifact to decide on, per this spec's Risks note | User | 2026-08-24 |

## Success Criteria

- [x] An approval raised by a hosted run can be actioned from the editor and appears resolved in the
      web — `tasks/02`, verified against a real server's `approve`/`reject` routes
- [x] The status-bar count matches the web nav exactly — `tasks/01`/`tasks/02`, same
      `GET /api/approvals?status=pending` endpoint
- [x] A finding opens the right file and line — `tasks/03`; "finding" is the run's `git_diff`
      (no separate finding entity exists), verified by code reading (no Extension Development Host
      in this environment — see `tasks/03`'s Evaluation Criteria)
- [x] Signed-out on-demand check behaves exactly as it does today — verified by code reading each
      task (01/02/03); every new code path gates on a PAT being present
- [x] No patch is applied to the working tree outside the API — `apiClient.approve()`/`.reject()`
      remain the only mutation path; `tasks/03`'s URI handler only opens files for reading

---

## Governing ADRs

- [0020-web-session-is-a-cookie-ide-uses-a-revocable-pat](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
- [0014-product-surfaces-as-one-platform-three-surfaces](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)
- [0008-local-first-distribution-via-claude-code-plugin](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)
- [0015-hosted-app-never-executes-read-only-per-run-cache](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
- [0016-local-first-path-stays-independent-of-hosted-accounts](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)
- [0011-multi-tool-plugin-distribution-mcp-scoped-to-agents](../../../../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
