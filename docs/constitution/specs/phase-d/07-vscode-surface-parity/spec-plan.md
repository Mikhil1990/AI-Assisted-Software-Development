# Spec Plan: VS Code Surface Parity

**Phase:** D — Product Surfaces
**Sequence:** D3
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md), [05-command-center-fleet-view](../05-command-center-fleet-view/spec-plan.md)
**Supersedes in scope:** the "thin CLI wrapper" posture of [phase-1/04](../../phase-1/04-ide-on-demand-check/spec-plan.md)
**Status:** ❌ Not built — forward spec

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
| 1 | Sign in from the IDE, sharing the web session | ❌ Not built | Credentials resolve from the environment exactly as for `agent-cli` today |
| 2 | Approval inbox in the editor, actionable | ❌ Not built | The IDE's highest-value addition — decisions arrive where the work is |
| 3 | Pending-work count in the status bar | ❌ Not built | Same number as the web nav, per [04](../04-workspace-shell-and-navigation/spec-plan.md) item 6 |
| 4 | Runs in flight visible in the IDE | ❌ Not built | A compact projection of [05](../05-command-center-fleet-view/spec-plan.md), not a re-implementation |
| 5 | On-demand check on the current diff | ✅ Built | `agentPlatform.runChangeImpact` → `agent-cli context --local` then `impact --local` |
| 6 | Gutter decorations by severity | ✅ Built | `src/diffHunks.ts` parses real unified-diff hunks; colored by deterministic blast-radius label |
| 7 | Report rendering | ✅ Built | Side Webview via `src/markdown.ts` (hand-rolled Markdown→HTML, no external dep) |
| 8 | Entry points beyond the command palette | ❌ Not built | Status bar and CodeLens are explicitly absent today |
| 9 | Deep-link handoff web ↔ IDE | ❌ Not built | Open this run's file/line in the editor; open this run in the web |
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
| 0 | Resolve the decisions below | — | Answers recorded here |
| 1 | HTTP client + session storage | `vscode_extension/src/` | `GET /api/me` succeeds from the IDE |
| 2 | Mirror the entity model | `vscode_extension/src/` | Types match [04](../04-workspace-shell-and-navigation/spec-plan.md)'s |
| 3 | Status-bar item with the pending count | `src/extension.ts`, `package.json` | Same number as the web |
| 4 | Inbox panel (tree or webview) | `vscode_extension/src/` | Pending approvals for this repo, readable |
| 5 | Approve / reject through the existing endpoints | `vscode_extension/src/` | Resolution is attributed and appears in the web |
| 6 | In-flight runs in the panel | `vscode_extension/src/` | Live where the transport allows, polled otherwise |
| 7 | Deep links both directions | `src/extension.ts`, web `App.tsx` | Finding → file:line; entity → web URL |
| 8 | Entry points beyond the palette | `package.json` § `contributes` | Status bar and at least one contextual entry point |
| 9 | Verify local-only mode is unchanged | `vscode_extension/` | Signed-out on-demand check behaves exactly as before |

### The invariant to encode in code, not prompt

Every approval action goes through the API. An extension that applies a patch to the working
tree directly bypasses `RepoLock` and re-introduces the concurrent-checkout race
`agent_core/orchestrator.py` was written to fix.

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**How does the IDE authenticate?**~~ **RESOLVED 2026-08-23 — see Verified Decisions.** Only the *acquisition ergonomics* remain, and they block nothing | VS Code's built-in auth provider API; paste a minted token; device-code flow | Determines security posture and how much of [01](../01-accounts-orgs-and-repo-connections/spec-plan.md)'s identity choice leaks into the client |
| 2 | ~~**What does a signed-in extension run against?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Always local `agent-cli`, using the API only for shared state; or run server-side when connected | Local keeps the current model and needs the CLI installed; server-side makes the extension a thin client and requires hosted execution ([01](../01-accounts-orgs-and-repo-connections/spec-plan.md) Decision 2) |
| 3 | ~~**Is the CLI still a hard prerequisite?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Yes, as today; or the connected extension works with no local install | This is the difference between a developer tool and a product anyone on the team can install |
| 4 | **Inbox panel: tree view or webview?** | Tree (native, cheap, limited rendering); webview (renders artifacts properly, reuses `markdown.ts`) | Approvals carry patches and specs that need real rendering; a tree view may not be able to show enough to decide on |
| 5 | **Does the extension gain a Claude Code plugin equivalent?** | Keep them separate; or one surface spec covering both | The plugin ([ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)) is the currently-shipping product and has its own six skills — leaving it out of Phase D may be the third surface gap |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **The extension holds a revocable bearer PAT**, minted from the web Settings screen by an already-signed-in user and stored in VS Code `SecretStorage` — sent as `Authorization: Bearer`. It is *not* a raw OIDC token and *not* a value in settings JSON. See [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md), which also breaks the circular deferral this row had with [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) step 7. **Still open, but blocking nothing:** how the token *gets* there — paste, device-code flow, or VS Code's built-in auth provider API. All three produce the same credential | User | 2026-08-23 |
| D2 | **Always local `agent-cli`; the hosted API is for shared state only** (approvals, run history, fleet view), never server-side execution — the hosted app never executes per [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) | User | 2026-08-23 |
| D3 | **Yes, the CLI stays a hard prerequisite for running agents.** Signed-in-only features (shared approvals state, fleet view) may work without a local install; executing an agent always requires the CLI, per [ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Consumes existing endpoints; adds no server routes and no agent logic |
| **Local-first** | [ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md) — signed-out use stays fully supported |
| **Shell** | Mirrors [04](../04-workspace-shell-and-navigation/spec-plan.md)'s entity model rather than inventing one |

---

## Success Criteria

- [ ] An approval raised by a hosted run can be actioned from the editor and appears resolved in the web
- [ ] The status-bar count matches the web nav exactly
- [ ] A finding opens the right file and line
- [ ] Signed-out on-demand check behaves exactly as it does today
- [ ] No patch is applied to the working tree outside the API

---

## Review Notes

When picked up: check the two-mode seam. Any feature that silently requires sign-in — or any
code path that mutates the working tree without going through the API — is the regression.
