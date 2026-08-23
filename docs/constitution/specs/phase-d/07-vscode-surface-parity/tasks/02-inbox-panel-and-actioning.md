# Task 02: Webview Inbox Panel & Approve/Reject

**Spec:** [VS Code Surface Parity](../spec-plan.md) — Implementation Plan steps 4, 5, 9 (inbox panel,
approve/reject through the existing endpoints, verify local-only mode is unchanged)

**Depends on:** [Task 01](01-http-client-session-and-status-bar.md), done and verified — `apiClient.ts`,
`platformSession.ts`, `types.ts`, the `agentPlatform.signIn`/`signOut` commands and status-bar count
all exist and this task builds on them as-is.

**Session split, continued:** task 01's own note deferred steps 4–9 to "task 02." That is more than
one session's worth once scoped concretely — this task covers the inbox's actionable core (steps 4, 5)
plus the cheap regression check (step 9) that belongs with any change touching `extension.ts`.
[Task 03](03-in-flight-runs-and-deep-links.md) (not yet written — write it only once this task is
verified) covers steps 6–8: in-flight runs in the panel, deep links both directions, and entry points
beyond the palette. Splitting here follows the same reasoning task 01 used: the inbox is Planned Scope
row 2, "the IDE's highest-value addition," and is substantial enough (a Webview, its message-passing
protocol, two new API calls, repo-scoped filtering) to verify on its own before layering runs/links/
entry-points on top.

All decisions this task touches are answered: D2 (always local `agent-cli`; API is for shared state
only, never execution), D4 (the inbox is a **Webview**, not a tree view, reusing `markdown.ts`).

---

## ⚠️ Before you start — address these first

**1. No server changes.** `GET /api/approvals?status=pending`, `POST /api/approvals/{id}/approve`, and
`POST /api/approvals/{id}/reject` (`agent_monitoring/api.py:1095-1140`) already exist and are generic
across approval types (patch pre-apply, PR merge) — this task is a pure consumer. Reject is
form-encoded (`reason: str = Form(...)`), not JSON — match that in `apiClient.ts`, don't send a JSON
body and get a 422.

**2. Bearer-PAT requests are CSRF-exempt by construction.** `_check_csrf` (`api.py:354-361`) only
enforces the `X-CSRF-Token` header for `identity.auth_source == "cookie"`; a PAT has
`auth_source == "token"` and is exempt — no CSRF token to thread through `apiClient.ts`. Do not invent
one.

**3. "Pending approvals for this repo" is a client-side join, not a new query parameter.** Planned
Scope row 2 and the Functional Behavior sketch both say "for this repo," but `Approval` carries only
`run_id`, and `/api/approvals` has no repo filter (`db.py::list_approvals`, `api.py:1095-1101`) — Data
Changes says this spec adds no storage. Resolve it client-side: fetch `GET /api/runs` (already
org-scoped, `Run.repo` is a plain string field) once per panel refresh, build a `run_id → repo` map,
and filter the approvals list against it. Determine "this repo" the same way `resolveRepoRoot` already
does for `runChangeImpact` (`extension.ts`) — the workspace folder's path, not a new setting; a simple
substring/basename match against `Run.repo` is enough, an exact remote-URL match is not required for
this task (task 03's deep-link work is a better place to tighten that, if it turns out to matter).

**4. The Webview only talks back to the extension host through `postMessage` — it never calls
`fetch` itself.** VS Code Webviews are additionally sandboxed; per D4, the panel reuses
`vscode_extension/src/markdown.ts` to render `patch_data`'s `explanation`/`patch` (mirror
`Approvals.tsx`'s `isPatch`/`JSON.parse(approval.patch_data)` handling — leave the diff blank on a
parse failure, don't crash the panel) and `pr_url`/`reason` for the PR-merge type, then posts
`{ command: "approve", id }` / `{ command: "reject", id, reason }` back via
`acquireVsCodeApi().postMessage`. The extension host's `onDidReceiveMessage` handler is what actually
calls `apiClient.approve()`/`.reject()` — keep `enableScripts: true` scoped to this one panel (the
existing `showReportWebview` panel stays `enableScripts: false`, unchanged).

**5. A resolved approval must disappear from the panel and the status-bar count must refresh in the
same action** — don't leave a stale "2 waiting" after the user actions one from the IDE. Re-run the
same `refreshCount()`/panel-refresh path `platformSession.ts` already polls on, right after a
successful approve/reject, rather than waiting for the next 60s tick.

**6. Additive only, same as task 01.** `runChangeImpact`/`clearDecorations` and everything task 01
built stay byte-for-byte unchanged except for the one new call site described in Step 4 below (opening
the panel from the status-bar item, which task 01 explicitly left as a no-op `command: undefined`).

**7. Re-check the baseline before your first edit.** `uv sync --extra dev --extra monitoring && uv run
pytest` — this task touches no Python; confirm the count matches task 01's close-out (77 passed) rather
than assuming. TypeScript verification is `npx tsc -p ./` plus the same real-server pattern task 01
used (`AGENT_MONITORING_AUTH_MODE=hosted`, Alembic at head, seeded via `db.py`) — extend the seed data
with a second approval belonging to a *different* repo, so the repo-filter join in Before-you-start #3
has something to reject as well as something to keep.

---

## Steps

1. **`apiClient.ts`: two new methods.** `listRuns()` → `Run[]` (`GET /api/runs`; add the `Run`
   interface to `types.ts`, mirroring `agent_monitoring/frontend/src/types.ts` lines 1–15 field-for-
   field — this is the pull-in task 01's Before-you-start #6 deferred). `approve(id: string)` → `POST
   /api/approvals/{id}/approve`, no body. `reject(id: string, reason: string)` → `POST
   /api/approvals/{id}/reject`, form-encoded `reason`. Both throw `ApiError` the same way `getMe()`
   does on a non-2xx response.
2. **`vscode_extension/src/inboxPanel.ts` (new).** Owns the Webview lifecycle: builds HTML (reusing
   `renderMarkdown` from `markdown.ts` for each approval's patch explanation), the `postMessage`
   protocol (`refresh`, `approve`, `reject` commands in; a rendered approval list out), and exposes a
   `show()`/`refresh()` pair `platformSession.ts` and `extension.ts` can call without knowing Webview
   internals — same separation task 01 kept between `platformSession.ts` (session/polling) and
   `extension.ts` (commands).
3. **Repo-scoped filtering.** Implement Before-you-start #3's join in `vscode_extension/src/
   repoFilter.ts` (new) — a separate module with no `vscode` import, so the join logic can be
   exercised in a plain Node process the same way `apiClient.ts` is (`inboxPanel.ts` itself imports
   `vscode` and can only run inside the extension host). Not inside `apiClient.ts`, which stays a
   thin, filter-free HTTP wrapper matching task 01's scope.
4. **Wire the status-bar item to the panel.** Task 01 left `command: undefined` on the status-bar item
   specifically for this step — set it to a new `agentPlatform.openInbox` command
   (`package.json` § `contributes.commands`, handler in `extension.ts`) that calls
   `inboxPanel.show()`.
5. **Approve/reject round-trip.** The Webview's `postMessage` handler in `extension.ts`/`inboxPanel.ts`
   calls `apiClient.approve()`/`.reject()`, then Before-you-start #5's same-action refresh.
6. **Regression check (step 9).** No code change expected here — confirm by reading (and, where the
   compiled-client pattern from task 01 applies, by exercising) that every code path added in Steps
   1–5 only runs when a PAT is present in `SecretStorage`; a signed-out `runChangeImpact` must behave
   exactly as it does today.

---

## Evaluation Criteria

- [x] `npx tsc -p ./` (from `vscode_extension/`) compiles with zero errors — verified
- [x] `types.ts`'s new `Run` interface matches `agent_monitoring/frontend/src/types.ts` lines 1–15
      field-for-field — verified by manual diff
- [x] Against a real running `hosted`-mode server (`AGENT_MONITORING_AUTH_MODE=hosted`, Alembic at
      head, seeded via `db.py` with two runs in different repos and two approvals): the **compiled**
      `out/apiClient.js` was exercised from a Node script — `listRuns()` returned both seeded runs;
      `reject(approval_a, "not needed")` (a `code_correction_patch`, whose reject path is a pure DB
      resolve with no external call) returned `status: "rejected"`, `reason: "not needed"`, and a
      follow-up `listPendingApprovals()` no longer listed it; `approve(approval_b)` (a
      `code_correction_pr` against a fake PR URL) threw `ApiError` with the real `gh pr merge failed:
      GraphQL: Could not resolve to a Repository...` detail — the non-2xx propagation path, exercised
      with a real failure rather than a mock; a garbage token threw `ApiError("Authentication
      required")`, consistent with task 01's `getMe()` check
- [x] The client-side repo-filter join (`repoFilter.ts`'s `filterApprovalsForRepo`): exercised directly
      from the same Node script (it has no `vscode` import, unlike `inboxPanel.ts`) — given the
      two-repo seed data, it returned only the approval whose run's `repo` matched the resolved
      workspace repo. Not verified through a live Webview (no way to drive one in this environment,
      same constraint task 01 recorded)
- [x] **Code-reading only, not live-verified:** the Webview HTML only calls `acquireVsCodeApi().
      postMessage` for `approve`/`reject`, never `fetch` — confirmed no network call originates inside
      the panel's own script (`grep fetch src/inboxPanel.ts` matches only a comment)
- [x] **Code-reading only, not live-verified:** `showReportWebview`'s panel (pre-existing) is
      unchanged — `enableScripts: false` still applies to it (`extension.ts`); only the new inbox panel
      sets `enableScripts: true` (`inboxPanel.ts`)
- [x] **Code-reading only, not live-verified:** `runChangeImpact`/`clearDecorations` and task 01's
      sign-in/out/status-bar code are unchanged except for the one new command registration
      (`agentPlatform.openInbox`) and the status-bar item's `command` field (set to it)
- [x] `uv run pytest` — 77 passed, unchanged (this task touches no Python)

---

## Review Notes

The regression this task's own scope makes easy: an approve/reject call that reaches the network
directly from the Webview's script context instead of round-tripping through the extension host's
`apiClient` — that would bypass the same `RepoLock`/API-only invariant the spec's Implementation Plan
calls out ("no patch is applied to the working tree outside the API"), and would also mean the PAT has
to be exposed to Webview script, which `SecretStorage` is specifically designed to avoid. Confirm the
Webview only ever posts messages and the extension host is the only thing holding the token or calling
`fetch`.
