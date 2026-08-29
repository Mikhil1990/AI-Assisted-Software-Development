# Spec Plan: VS Code Surface Parity

**Phase:** D — Product Surfaces
**Sequence:** D3
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md), [05-command-center-fleet-view](../05-command-center-fleet-view/spec-plan.md)
**Supersedes in scope:** the "thin CLI wrapper" posture of [phase-1/04](../../phase-1/04-ide-on-demand-check/spec-plan.md)
**Status:** `built` · 2026-08-24 · `tasks/01`–`03` all done: sign-in/PAT session/status-bar count, approval inbox/actioning, in-flight runs, deep links, entry points beyond the palette

## Start here

- All five open decisions are closed (Verified Decisions D1–D5 below). D1's credential *type* was
  already settled by [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md);
  2026-08-24 closed the remaining acquisition-ergonomics question (paste-only for v1). D4 and D5 were
  decided fresh that same session.
- **`tasks/01` is done and verified (2026-08-24)** — see
  [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)'s dated entry.
  Implementation Plan steps 1–3 (HTTP client, session storage via paste-a-PAT, entity model mirroring
  [04](../04-workspace-shell-and-navigation/spec-plan.md), status-bar count) are built:
  `vscode_extension/src/{apiClient,platformSession,types}.ts`, two new commands
  (`agentPlatform.signIn`/`signOut`), and the `agentPlatform.apiBaseUrl` setting. **Not live-verified
  in a real Extension Development Host** — no GUI in this environment, same constraint prior Phase D
  sessions hit; verified instead by compiling and exercising the compiled `apiClient.js` against a
  real running `hosted`-mode server, plus code reading for the VS Code-API-only paths (`SecretStorage`,
  status-bar lifecycle). See the task file's Evaluation Criteria for exactly which is which.
- **`tasks/02` is done and verified (2026-08-24)** — covers Implementation Plan steps 4, 5, 9
  (Webview inbox per D4 reusing `markdown.ts`, approve/reject via the existing `/api/approvals/{id}/
  approve|reject` routes with a client-side repo-filter join since no server route/column changes are
  in scope, and the local-only regression check). Splits steps 6–9 further than the original
  two-session estimate: the inbox is substantial enough (Webview message-passing protocol, two new API
  calls, repo-scoped filtering) to verify on its own before layering in-flight runs and deep links on
  top — see the task file's own framing note. `vscode_extension/src/{inboxPanel,repoFilter}.ts` are
  new; `apiClient.ts` gained `listRuns`/`approve`/`reject`; `types.ts` gained `Run`;
  `platformSession.ts`'s status-bar item now targets the new `agentPlatform.openInbox` command.
  **Not live-verified in a real Extension Development Host** (same constraint as task 01) — verified
  instead by exercising the compiled `apiClient.js`/`repoFilter.js` against a real running
  `hosted`-mode server, including a real `gh pr merge` failure for the approve-error path, plus code
  reading for the Webview-only paths. See `tasks/02`'s Evaluation Criteria for exactly which is which.
- **`tasks/03` is done and verified (2026-08-24)** — covers Implementation Plan steps 6, 7, 8
  (in-flight runs in the panel, deep links both directions, entry points beyond the palette). Spec 05
  ("Command Center — Multi-Run Fleet View") is a forward spec with no `/api/activity` or live
  transport built yet, so step 6 uses `GET /api/runs` filtered to `status === "running"` (already
  fetched for task 02's repo-filter join) instead — a straight swap for `/api/activity` once spec 05
  ships, not a redesign. Web → IDE deep link is a `vscode://agent-platform.
  agent-platform-change-impact/openRun?runId=<id>` URI handler that reuses the local on-demand check's
  `parseDiffHunks`/`applyDecorationsFromContext` against `GET /api/runs/{run_id}/context`'s
  `git_diff` — there is no separate "finding" entity in the data model. IDE → web reuses spec 04's
  canonical `/orgs/{org}/runs/{id}` URL for runs; approvals have no per-id route yet (spec 04 Planned
  Scope row 3, still partial) so that link uses the `#run-{run_id}` anchor `Approvals.tsx` already
  renders rather than inventing a new frontend route. Entry point beyond the palette:
  `contributes.menus["scm/title"]`. `vscode_extension/src/{apiClient,repoFilter,platformSession,
  inboxPanel,extension}.ts` and `package.json` gained the above; `agent_monitoring/frontend/src/
  pages/RunDetail.tsx` gained the "Open in IDE" link. **Not live-verified in a real Extension
  Development Host** (same constraint as tasks 01/02) — verified instead by exercising the compiled
  `apiClient.js`/`repoFilter.js` against a real running `hosted`-mode server with a seeded in-flight
  run and a real `git_diff` context snapshot, plus code reading for the Webview/URI-handler/manifest-
  only paths. See `tasks/03`'s Evaluation Criteria for exactly which is which.
- Before starting task 02: read [01](../01-accounts-orgs-and-repo-connections/spec-plan.md)'s PAT mint/list/
  revoke routes (its step 7, per ADR 0020) and [04](../04-workspace-shell-and-navigation/spec-plan.md)'s
  entity model — this spec mirrors both rather than inventing its own.

---

## Problem

The VS Code extension and the web app are two products that happen to share a CLI. The
extension (`vscode_extension/`) shells out to `agent-cli` on the developer's machine, gutter-
decorates the diff's changed lines, and renders the impact report in a Webview. It has no
session, no org, no knowledge that runs exist elsewhere, no inbox, and two commands — both
reachable only from the command palette (`agentPlatform.runChangeImpact`,
`agentPlatform.clearDecorations`).

So an engineer working in the editor cannot see that a run they started is still going, cannot
act on an approval waiting for them, and cannot get from an artifact in the web app to the code
it concerns without copying a path by hand. [ADR 0014](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)
commits to "same platform, different surfaces" — this spec is the surface half.

**Different, not lesser.** The IDE keeps the affordances only an editor has (gutters,
in-file navigation, running against uncommitted work) and gains the platform's shared state.
It does not become a second dashboard.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Sign in from the IDE, sharing the web session | ✅ Built 2026-08-24 | `agentPlatform.signIn`/`signOut`, bearer PAT pasted into `SecretStorage` (`platformSession.ts`) |
| 2 | Approval inbox in the editor, actionable | ✅ Built 2026-08-24 | Webview reusing `markdown.ts`, repo-scoped via a client-side join, approve/reject through the existing routes; `tasks/02` |
| 3 | Pending-work count in the status bar | ✅ Built 2026-08-24 | Polls `GET /api/approvals?status=pending`, same endpoint as the web nav badge |
| 4 | Runs in flight visible in the IDE | ✅ Built 2026-08-24 | `GET /api/runs` filtered to `status === "running"`, repo-scoped — stand-in for [05](../05-command-center-fleet-view/spec-plan.md)'s not-yet-built `/api/activity`; `tasks/03` |
| 5 | On-demand check on the current diff | ✅ Built | `agentPlatform.runChangeImpact` → `agent-cli context --local` then `impact --local` |
| 6 | Gutter decorations by severity | ✅ Built | `src/diffHunks.ts` parses real unified-diff hunks; colored by deterministic blast-radius label |
| 7 | Report rendering | ✅ Built | Side Webview via `src/markdown.ts` (hand-rolled Markdown→HTML, no external dep) |
| 8 | Entry points beyond the command palette | ✅ Built 2026-08-24 | Status bar (`tasks/02`) plus `contributes.menus["scm/title"]`; `tasks/03` |
| 9 | Deep-link handoff web ↔ IDE | ✅ Built 2026-08-24 | Web → IDE via a `vscode://` URI handler jumping to the run's first changed file/line; IDE → web via the canonical `/orgs/{org}/runs/{id}` URL for runs and the existing `#run-{run_id}` anchor for approvals (no per-id approval route yet — spec 04 row 3); `tasks/03` |
| 10 | Offline / local-only mode still works | ✅ Built | Must **stay** working — see Contracts |
| 11 | Marketplace publication | ❌ Not built | Dev host or hand-built `.vsix` today; see [status/plugin-packaging.md](../../../../status/plugin-packaging.md) |
| 12 | Authoring/editing agent output in the IDE | — | **Out of scope.** Edit-before-approve is [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md)'s open decision, not a surface question |
| 13 | Per-hunk inline review comments | — | **Out of scope** for Phase D — [ADR 0014](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) § Rejected alternatives |

---

## Existing System Fit

| Concern | Existing module | State |
|---|---|---|
| Extension entry point | `vscode_extension/src/extension.ts` | Two commands, both palette-only |
| Diff hunk parsing | `vscode_extension/src/diffHunks.ts` | Real unified-diff parsing, verified against sample input |
| Markdown rendering | `vscode_extension/src/markdown.ts` | Deliberately dependency-free, mirroring `agent_core/integrations/html_markdown.py` |
| Settings | `vscode_extension/package.json` § `contributes.configuration` | `agentCliCommand`, `repoPath`, `detectionMode` |
| Local analysis | `agent-cli context --local` (deterministic), `agent-cli impact --local` (LLM) | The two calls the extension makes |
| Platform read API | `agent_monitoring/api.py:213-347` | `/api/runs`, `/api/approvals`, `/api/jobs` — the extension talks to none of them |
| Approve / reject | `agent_monitoring/api.py:332,347` | Generic across approval types — the IDE can reuse them unchanged |
| Live updates | [05](../05-command-center-fleet-view/spec-plan.md) Decision 2 | Whatever transport that spec picks, this one consumes |

**The extension has no HTTP client at all today** — it is a subprocess wrapper. Adding one is
the substantive change, and it is what makes the session shareable.

---

## Functional Behavior (proposed)

```
Open the workspace
  → extension detects the connected repo (or offers to connect it)
  → status bar: "2 waiting"  ← same count as the web nav
  → click → inbox panel: pending approvals for this repo, newest first
       open one → read the artifact → Approve / Reject with a reason
       → resolved, attributed to me (spec 03), visible in the web immediately
  → runs in flight for this repo shown in the same panel
  → open a run's finding → jumps to the file and line
  → "Open in web" on any entity → the canonical deep link from spec 04
  → no sign-in? on-demand check still works exactly as it does today
```

---

## API Contract (proposed)

No new server routes. The extension becomes a client of what exists:

| Route | Used for |
|---|---|
| `GET /api/me` | Session and org resolution |
| `GET /api/activity` (from [05](../05-command-center-fleet-view/spec-plan.md)) | Runs in flight, filtered to this repo |
| `GET /api/approvals?status=pending` | Inbox |
| `POST /api/approvals/{id}/approve` \| `/reject` | Actioning, unchanged |
| live transport | Status-bar count and inbox freshness |

---

## Data Changes

None. This spec adds a consumer, not storage.

---

## Contracts (proposed)

- **No agent logic in TypeScript.** The extension stays a client — of the CLI locally, of the
  API remotely. [phase-1/04](../../phase-1/04-ide-on-demand-check/spec-plan.md) already
  establishes "no reimplemented agent logic"; that holds.
- **Local-only mode is not a fallback, it is a supported mode.** A developer with no account
  keeps the on-demand check, per [ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)
  and [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) Decision 5.
- **One entity model.** The extension mirrors [04](../04-workspace-shell-and-navigation/spec-plan.md)'s
  model; it does not invent IDE-specific entities.
- **The count is the same number.** Status bar and web nav read one endpoint.

---

## Risks & Open Questions

- **Two modes in one extension** — local subprocess and remote API — is the main complexity, and
  every feature must decide which mode it needs. Getting this wrong makes the extension either
  useless offline or useless online.
- Credential handling: the extension adds none today ("credentials resolve exactly as they do
  for `agent-cli` from a terminal"). A shared web session means storing a token, which is new
  security surface in a client the team does not control the distribution of.
- The extension is unpublished. Everything here is reachable only via dev host or a hand-built
  `.vsix` until Marketplace publication happens.
- Approving a patch from the IDE while the same checkout is being mutated is exactly the race
  `RepoLock` exists for. The IDE must go through the API, never touch the working tree itself.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below | — | ✅ 2026-08-24 — Verified Decisions D1–D5 |
| 1 | HTTP client + session storage | `vscode_extension/src/{apiClient,platformSession}.ts` | ✅ 2026-08-24 — `GET /api/me` succeeds from the IDE (verified against the compiled client, not a live GUI session — see `tasks/01`) |
| 2 | Mirror the entity model | `vscode_extension/src/types.ts` | ✅ 2026-08-24 — Types match [04](../04-workspace-shell-and-navigation/spec-plan.md)'s field-for-field |
| 3 | Status-bar item with the pending count | `src/extension.ts`, `package.json` | ✅ 2026-08-24 — Same number as the web (same endpoint) |
| 4 | Inbox panel (tree or webview) | `vscode_extension/src/{inboxPanel,repoFilter}.ts` | ✅ 2026-08-24 — Webview per D4, pending approvals for this repo readable (repo-scoped via `repoFilter.ts`'s client-side join — see `tasks/02`) |
| 5 | Approve / reject through the existing endpoints | `vscode_extension/src/{apiClient,inboxPanel}.ts` | ✅ 2026-08-24 — `apiClient.approve()`/`.reject()` verified against a real server (real `gh pr merge` failure and a real DB resolve — see `tasks/02`); attribution/web visibility follow from reusing the existing routes unchanged |
| 6 | In-flight runs in the panel | `vscode_extension/src/{inboxPanel,repoFilter,apiClient}.ts` | ✅ 2026-08-24 — Polled (spec 05's live transport doesn't exist yet), `GET /api/runs` filtered to `status === "running"` and repo-scoped, verified against a real server — see `tasks/03` |
| 7 | Deep links both directions | `src/extension.ts`, web `RunDetail.tsx` | ✅ 2026-08-24 — Web → IDE: `vscode://` URI handler jumps to the run's first changed file/line via `getRunContext`/`parseDiffHunks`. IDE → web: canonical `/orgs/{org}/runs/{id}` for runs, the existing `#run-{run_id}` anchor for approvals (no per-id approval route exists — spec 04 row 3, not this spec's gap to close) — see `tasks/03` |
| 8 | Entry points beyond the palette | `package.json` § `contributes` | ✅ 2026-08-24 — Status bar (`tasks/02`) plus `contributes.menus["scm/title"]` — see `tasks/03` |
| 9 | Verify local-only mode is unchanged | `vscode_extension/` | ✅ 2026-08-24 — Confirmed by code reading: all task 02/03 additions are additive, `runChangeImpact`/`clearDecorations` untouched (see `tasks/02`, `tasks/03`) |

### The invariant to encode in code, not prompt

Every approval action goes through the API. An extension that applies a patch to the working
tree directly bypasses `RepoLock` and re-introduces the concurrent-checkout race
`agent_core/orchestrator.py` was written to fix.

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**How does the IDE authenticate?**~~ **RESOLVED 2026-08-24 — see Verified Decisions.** | VS Code's built-in auth provider API; paste a minted token; device-code flow | Determines security posture and how much of [01](../01-accounts-orgs-and-repo-connections/spec-plan.md)'s identity choice leaks into the client |
| 2 | ~~**What does a signed-in extension run against?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Always local `agent-cli`, using the API only for shared state; or run server-side when connected | Local keeps the current model and needs the CLI installed; server-side makes the extension a thin client and requires hosted execution ([01](../01-accounts-orgs-and-repo-connections/spec-plan.md) Decision 2) |
| 3 | ~~**Is the CLI still a hard prerequisite?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Yes, as today; or the connected extension works with no local install | This is the difference between a developer tool and a product anyone on the team can install |
| 4 | ~~**Inbox panel: tree view or webview?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | Tree (native, cheap, limited rendering); webview (renders artifacts properly, reuses `markdown.ts`) | Approvals carry patches and specs that need real rendering; a tree view may not be able to show enough to decide on |
| 5 | ~~**Does the extension gain a Claude Code plugin equivalent?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | Keep them separate; or one surface spec covering both | The plugin ([ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)) is the currently-shipping product and has its own six skills — leaving it out of Phase D may be the third surface gap |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **The extension holds a revocable bearer PAT**, minted from the web Settings screen by an already-signed-in user and stored in VS Code `SecretStorage` — sent as `Authorization: Bearer`. It is *not* a raw OIDC token and *not* a value in settings JSON. See [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md), which also breaks the circular deferral this row had with [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) step 7. **Acquisition in v1 is paste-only:** the user mints a PAT on the web Settings screen and pastes it into a VS Code input box, stored via `SecretStorage`. Device-code flow and VS Code's built-in `AuthenticationProvider` API remain valid ergonomic upgrades later — both would produce the same credential, and neither is required to ship v1 | User | 2026-08-23 (paste-only ergonomics decided 2026-08-24) |
| D2 | **Always local `agent-cli`; the hosted API is for shared state only** (approvals, run history, fleet view), never server-side execution — the hosted app never executes per [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) | User | 2026-08-23 |
| D3 | **Yes, the CLI stays a hard prerequisite for running agents.** Signed-in-only features (shared approvals state, fleet view) may work without a local install; executing an agent always requires the CLI, per [ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) | User | 2026-08-23 |
| D4 | **The inbox panel is a Webview**, not a native tree view — it reuses `vscode_extension/src/markdown.ts` (already built, dependency-free) to render approval artifacts (patches, specs) properly. A tree view cannot show enough of an artifact to decide on, per this spec's own Risks note | User | 2026-08-24 |
| D5 | **The extension and the Claude Code plugin stay separate distributions.** This spec does not fold the plugin's six skills (`claude_plugin/skills/`) into the VS Code extension. The plugin remains a distinct distribution for a different host per [ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)/[ADR 0011](../../../../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md); absorbing it would double this spec's already-substantial scope (HTTP client, session storage, inbox, deep links) without new information forcing the call. This resolves [ADR 0014](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)'s open "fourth surface" question and [vision open-question #18](../../../../vision/open-questions.md) for Phase D's purposes: "three surfaces" stands | User | 2026-08-24 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Consumes existing endpoints; adds no server routes and no agent logic |
| **Local-first** | [ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md) — signed-out use stays fully supported |
| **Shell** | Mirrors [04](../04-workspace-shell-and-navigation/spec-plan.md)'s entity model rather than inventing one |

---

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

## Review Notes

When picked up: check the two-mode seam. Any feature that silently requires sign-in — or any
code path that mutates the working tree without going through the API — is the regression.
