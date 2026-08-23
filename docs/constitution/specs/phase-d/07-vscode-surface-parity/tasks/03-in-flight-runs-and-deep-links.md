# Task 03: In-Flight Runs, Deep Links, and Entry Points

**Spec:** [VS Code Surface Parity](../spec-plan.md) — Implementation Plan steps 6, 7, 8 (in-flight
runs in the panel, deep links both directions, entry points beyond the palette)

**Depends on:** [Task 01](01-http-client-session-and-status-bar.md) and
[Task 02](02-inbox-panel-and-actioning.md), both done and verified — `apiClient.ts`,
`platformSession.ts`, `types.ts`, `inboxPanel.ts`, `repoFilter.ts` all exist and this task builds on
them as-is. This is the last task in the spec; when it closes, phase-d/07's Planned Scope rows 4, 8,
9 flip to ✅ and the spec's Success Criteria are checked off.

All decisions this task touches are already answered: D2 (always local `agent-cli`; the hosted API
is for shared state only, never execution) and D4 (Webview, not tree view — this task extends the
same panel rather than adding a new one).

---

## ⚠️ Before you start — address these first

**1. Spec 05 ("Command Center — Multi-Run Fleet View") is a forward spec, not built.** The spec plan's
own Implementation Plan and API Contract point step 6 at spec 05's `/api/activity` merged feed and its
Decision 2 live transport (SSE/WebSocket) — neither exists (`grep -rn "api/activity" agent_monitoring/`
returns nothing; spec 05's `spec-plan.md` Status line reads "❌ Not built — forward spec"). Building
against endpoints that don't exist isn't an option, so this task uses what already exists instead:
`GET /api/runs` (already fetched by `repoFilter.ts`'s join, via `apiClient.listRuns()`) filtered to
`status === "running"`, polled on the same cycle `platformSession.ts` already uses (60s) — no live
transport. This is a **scoping call within the already-decided step 6, not a new spec decision**: it
delivers Planned Scope row 4 ("Runs in flight visible in the IDE") today with what's built, and is a
straight swap for `/api/activity` once spec 05 ships — nothing here needs to be redesigned when it
does, since `Run.status` is the same field spec 05 would also read.

**2. "A finding opens the right file and line" (Planned Scope row 9, Success Criteria) has no
separate "finding" entity — there isn't one anywhere in the codebase (`grep -rn "class Finding"`
returns nothing).** What actually carries file/line information is the same `git_diff` field
`extension.ts`'s `applyDecorationsFromContext` already parses for the **local** on-demand check via
`parseDiffHunks` (`diffHunks.ts`). For a **hosted** run, `GET /api/runs/{run_id}/context`
(`agent_monitoring/api.py:944-956`) returns `{ context, pipeline_stages }` where `context.git_diff` is
the identical shape (same `agent_core/context/context_bus.py` writer, `git_diff` and
`product_understanding.blast_radius_score` fields both present) — reuse `parseDiffHunks` and the same
severity-color logic against it rather than inventing a second "finding" concept. Jumping to "the
right file and line" means: parse the run's `git_diff`, take the first changed file/line (or apply the
same gutter decorations as the local path does, then reveal the first one) — do not block on a finer
per-comment/per-issue granularity nothing in the data model supports today.

**3. Web → IDE uses a `vscode://` URI, not a new server route.** VS Code registers extensions'
`publisher.name` as a URI scheme automatically; this extension's is
`vscode://agent-platform.agent-platform-change-impact/...` (from `package.json`'s `publisher`/`name`).
Register a handler via `vscode.window.registerUriHandler` in `extension.ts` for
`vscode://agent-platform.agent-platform-change-impact/openRun?runId=<id>` — the web app's "Open in
IDE" link (Step 3 below) just renders that URI as a plain `<a href>`; VS Code's OS-level URI
association does the rest. No new API route, per this spec's own Data/API Contract sections ("No new
server routes").

**4. IDE → web needs the org id, which isn't cached anywhere yet.** `apiClient.getMe()` returns it
(`Me.org_id`), but nothing today stores it after sign-in. Add a `orgId` field `PlatformSession` caches
alongside the existing PAT check in `restore()`/`signIn()` (one extra `getMe()` call, already made for
sign-in verification in `signIn()` — just keep the result instead of discarding it) and exposes via a
new `getOrgId(): Promise<string | undefined>` the inbox panel can call. Web URL shape:
`{apiBaseUrl}/app/orgs/{orgId}/runs/{runId}` for a run — the canonical URL spec 04 Verified Decisions
already establishes and `App.tsx` already routes (`runs/:runId`, `agent_monitoring/frontend/src/
App.tsx:126`).

**5. Approvals have no per-id route to deep-link to — use the anchor that already exists instead of
adding one.** Spec 04's own Planned Scope row 3 records this as a known partial
(`/runs/{run_id}` exists; approvals/sessions/agents don't) and `App.tsx` only routes `approvals` as a
list, no `:id`. Adding a new frontend route here would be inventing navigation structure this task's
spec doesn't own (that gap is spec 04's, not 07's, to close). `Approvals.tsx`'s `ApprovalCard` already
renders `<div id={`run-${approval.run_id}`}>` per card (`Approvals.tsx:57`, unused today) — reuse it:
the IDE's "Open in web" for an approval links to `{apiBaseUrl}/app/orgs/{orgId}/approvals#run-
{run_id}`, a plain URL fragment the browser scrolls to natively, no route change needed. This is
narrower than the spec's Functional Behavior sketch ("Open in web on any entity → the canonical deep
link from spec 04") for approvals specifically — record this gap in the task's Evaluation Criteria
rather than silently widening scope to add a route spec 04 hasn't decided to add.

**6. Additive only, same as tasks 01 and 02.** Everything task 01/02 built — sign-in/out, status bar,
the inbox panel's approve/reject round-trip, `runChangeImpact`/`clearDecorations` — stays unchanged
except for the specific new call sites named in Steps below.

**7. Re-check the baseline before your first edit.** `uv sync --extra dev --extra monitoring && uv run
pytest` — confirm the count matches task 02's close-out (**77 passed**) rather than assuming; this
task touches Python only in `RunDetail.tsx`'s companion nothing (no backend change) plus
`Approvals.tsx`/`RunDetail.tsx` (frontend). TypeScript verification is `npx tsc -p ./` (from
`vscode_extension/`) plus the same real-server pattern tasks 01/02 used
(`AGENT_MONITORING_AUTH_MODE=hosted`, Alembic at head, seeded via `db.py`) — extend the seed data with
one run at `status="running"` so Step 1's filter and Step 2's context-fetch both have something real
to exercise.

---

## Steps

1. **`apiClient.ts`: one new method.** `getRunContext(runId: string)` → `RunContextResponse`-shaped
   `{ context: Record<string, unknown> | null; pipeline_stages: unknown[] }` (`GET /api/runs/{run_id}/
   context`), mirroring `getMe()`'s error handling. Add the `RunContextResponse` shape to `types.ts`
   (mirror `agent_monitoring/frontend/src/types.ts:36-39` field-for-field, same pull-in pattern task
   02 used for `Run`).
2. **`repoFilter.ts`: `filterRunsForRepo(runs, repoRoot)`.** Same basename-match join
   `filterApprovalsForRepo` already does, extracted into a shared `matchesRepo(repo, repoRoot)` helper
   both functions call rather than duplicating the basename logic.
3. **`platformSession.ts`: cache the org id.** `signIn()`'s existing `client.getMe()` call (made to
   verify the pasted token) keeps its result instead of discarding it; store `orgId` alongside the PAT
   check. Add `getOrgId(): Promise<string | undefined>` — reads the cached value, or calls `getMe()`
   once and caches it if the extension was restored from a prior session (`restore()`) rather than a
   fresh `signIn()`.
4. **`inboxPanel.ts`: a "Runs in flight" section.** `refresh()` already fetches `listRuns()` for the
   repo-filter join (task 02) — reuse that same response, filter to `status === "running"` via
   `filterRunsForRepo`, and render a second section above or below the approvals list (repo, action,
   started-at, same visual language as the approval cards). Poll on the same cycle as the rest of the
   panel — no separate timer.
5. **"Open in web" on every run and approval card.** Per Before-you-start #3-#5: a run card gets
   `{apiBaseUrl}/app/orgs/{orgId}/runs/{run_id}`; an approval card gets `{apiBaseUrl}/app/orgs/{orgId}/
   approvals#run-{run_id}`. Rendered as a plain link the Webview's `postMessage`-only script opens via
   `vscode.env.openExternal` (new `postMessage` command `openExternal` with a `url`, handled in
   `inboxPanel.ts`'s message handler) — the Webview itself still never calls `fetch`/navigates
   directly, consistent with task 02's Before-you-start #4 constraint. If `getOrgId()` resolves
   `undefined` (PAT present but org id never resolved), omit the link rather than build a broken URL.
6. **`vscode.window.registerUriHandler` in `extension.ts`.** Handles
   `vscode://agent-platform.agent-platform-change-impact/openRun?runId=<id>`: calls
   `apiClient.getRunContext(runId)` via the existing `session.getClient()` accessor, extracts
   `context.git_diff`, reuses `parseDiffHunks`/`applyDecorationsFromContext` (already in this file —
   factor the local-path-resolution difference out, since the hosted run's `repo` field is a string
   like task 02's seed data, not necessarily the open workspace's path; if no workspace matches, open
   the file untethered via `vscode.workspace.openTextDocument` on a best-effort relative path resolve
   against the current workspace root, per Before-you-start #2 — a signed-out or repo-mismatched click
   shows an error message rather than silently no-op'ing). Opens the first changed file at its first
   changed line via `vscode.window.showTextDocument` + `TextEditor.revealRange`.
7. **Web side: "Open in IDE" link.** `RunDetail.tsx` gets a plain `<a href="vscode://agent-platform.
   agent-platform-change-impact/openRun?runId={run.run_id}">Open in IDE</a>` near the existing header
   (no new dependency — same plain-anchor pattern the approval card already uses for `pr_url`,
   `Approvals.tsx:67`). Not added to `Approvals.tsx`'s `ApprovalCard`: an approval's `run_id` already
   gets one for free once `RunDetail.tsx` is reachable from it, and inventing a second entry point for
   the same URI on the approval card itself is scope this step doesn't need.
8. **Entry point beyond the palette.** Status bar is already the palette-independent entry point task
   02 wired (`agentPlatform.openInbox` on the status-bar item). Add one more, contextual one:
   `package.json` § `contributes.menus.scm/title` — `agentPlatform.openInbox` as a Source Control view
   title-bar icon (`group: "navigation"`), so opening the inbox doesn't require either the palette or
   remembering the status bar exists. `when` clause: none needed — the command is a no-op-safe check
   already (`inboxPanel.show()` renders an empty panel when signed out, same as today).
9. **Regression check.** Confirm by reading that every new code path (Steps 1–8) only executes when a
   PAT is present in `SecretStorage` (Step 6's URI handler included — a signed-out click on "Open in
   IDE" must show a clear error, not a silent failure or a crash) and that `runChangeImpact`/
   `clearDecorations` and tasks 01/02's code are otherwise byte-for-byte unchanged.

---

## Evaluation Criteria

- [x] `npx tsc -p ./` (from `vscode_extension/`) compiles with zero errors — verified, and
      `agent_monitoring/frontend`'s `npx tsc --noEmit -p .` also compiles clean (`RunDetail.tsx`'s
      new anchor)
- [x] `types.ts`'s new `RunContextResponse` shape matches `agent_monitoring/frontend/src/
      types.ts:36-39` field-for-field — verified by manual diff
- [x] Against a real running `hosted`-mode server (`AGENT_MONITORING_AUTH_MODE=hosted` with dummy OIDC
      config, Alembic migrated to head via `get_connection`, seeded directly via `db_sqlite.py`: one
      org/user/PAT, a `status="running"` run in this checkout's own repo name
      ("AI-Assisted-Software-Development") with a context snapshot carrying a real unified `git_diff`
      touching `foo.py`, and a second `status="running"` run in a different repo): the **compiled**
      `out/apiClient.js`/`out/repoFilter.js` were exercised from a standalone Node script —
      `getMe()` returned the exact seeded `Me` shape; `listRuns()` returned both seeded runs;
      `filterRunsForRepo(runs, repoRoot)` returned exactly the one run whose repo matched, not the
      other-repo one; `getRunContext(run_id)` returned `{ context, pipeline_stages }` with the seeded
      `context.git_diff` containing `foo.py`; a garbage bearer token threw
      `ApiError("Authentication required")`, consistent with tasks 01/02's `getMe()` check
- [x] `filterRunsForRepo`/`filterApprovalsForRepo` share a `matchesRepo` helper — verified by reading
      `repoFilter.ts`; no duplicated basename-match logic
- [x] **Code-reading only, not live-verified (no Extension Development Host in this environment, same
      constraint tasks 01/02 recorded):** `platformSession.ts`'s `getOrgId()` — it imports `vscode`
      and can't run in the plain-Node harness `apiClient.ts`/`repoFilter.ts` use, unlike task 01/02's
      claims about those two files. Confirmed by reading: `signIn()` now keeps `client.getMe().org_id`
      instead of discarding it; `getOrgId()` returns the cached value or falls back to one `getMe()`
      call when unset (the `restore()` cold-start path)
- [x] **Code-reading only, not live-verified:** the Webview's "Open in web" links call
      `vscode.env.openExternal` via a `postMessage` round-trip through the extension host
      (`inboxPanel.ts`'s `handleMessage` on `command: "openExternal"`), never `window.open`/direct
      navigation from the panel's own script (`grep window.open src/inboxPanel.ts` — no match)
- [x] **Code-reading only, not live-verified:** `registerUriHandler`'s handler (`extension.ts`)
      resolves `git_diff` from `getRunContext`, reuses `parseDiffHunks` via the new
      `openFirstChangedLocation` helper, and opens the first changed file/line via
      `showTextDocument`/`revealRange`; a missing client or missing workspace folder calls
      `vscode.window.showErrorMessage` before attempting the fetch, not a silent return
- [x] **Code-reading only, not live-verified:** `RunDetail.tsx`'s new anchor renders
      `vscode://agent-platform.agent-platform-change-impact/openRun?runId={run.run_id}` with the run's
      real id (matches `package.json`'s `publisher`/`name`: `agent-platform`/
      `agent-platform-change-impact`)
- [x] `package.json`'s `contributes.menus["scm/title"]` includes `agentPlatform.openInbox` with
      `group: "navigation"` — verified by reading the manifest (`claude plugin validate --strict` is
      not applicable here, this is the VS Code extension manifest, not the Claude plugin one)
- [x] `uv run pytest` — 77 passed, unchanged (this task touches no Python)
- [x] Approval "Open in web" links use the `#run-{run_id}` fragment against the existing
      `Approvals.tsx:57` anchor, not a new `:approvalId` route — confirmed by reading `inboxPanel.ts`'s
      `renderApprovalHtml`/`webLink` call sites: Before-you-start #5's scoping call was followed, not
      silently widened

---

## Review Notes

The regression this task's own scope makes easy: a "finding" jump or "Open in web" link that treats
spec 05's `/api/activity`/live-transport or spec 04's missing `/approvals/{id}` route as already built
and calls them anyway — both would compile against nothing and only fail at runtime, past what
`tsc` catches. Confirm every new network call in this task's diff targets a route that exists today
(`grep` `api.py` for it) and every deep link either targets an existing frontend route or the
`#run-{run_id}` anchor already in `Approvals.tsx` — not a route this task quietly invented.

Second: confirm the URI handler never applies a patch or otherwise mutates the working tree — it only
opens a file for reading. Jumping to a finding is navigation, not action; the invariant this spec's
Implementation Plan calls out ("every approval action goes through the API") is about `apiClient.
approve()`/`.reject()`, and Step 6's file-open path must stay clearly on the read-only side of that
line.
