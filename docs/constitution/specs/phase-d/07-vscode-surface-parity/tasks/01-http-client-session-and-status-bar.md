# Task 01: HTTP Client, PAT Session, Entity Model & Status-Bar Count

**Spec:** [VS Code Surface Parity](../spec-plan.md) — Implementation Plan steps 1–3 (HTTP client +
session storage, mirror the entity model, status-bar item)

**Depends on:** [phase-d/01](../../01-accounts-orgs-and-repo-connections/spec-plan.md), complete —
`POST /api/tokens` (mint), `GET /api/tokens` (list), `DELETE /api/tokens/{id}` (revoke), and
bearer-PAT resolution in `get_identity` (`agent_monitoring/api.py:466-502`) all exist and this task
consumes them as-is, no server changes.

**Session split:** this spec's Implementation Plan is at least two sessions. This task stops before
the inbox panel — it gets the extension from "no HTTP client at all" to "signed in, and the status
bar shows the same pending count as the web nav." [Task 02](02-inbox-panel-and-actioning.md) (not yet
written — write it only once this task is verified) covers steps 4–9: the Webview inbox (D4),
approve/reject, in-flight runs, deep links, and the palette-only → status-bar/CodeLens entry points.

All decisions this task touches are answered: D1 (bearer PAT in `SecretStorage`, acquisition is
paste-only for v1), D2 (always local `agent-cli`, API is for shared state only), D3 (CLI stays a hard
prerequisite).

---

## ⚠️ Before you start — address these first

**1. This is an additive mode, not a replacement.** The two existing commands
(`agentPlatform.runChangeImpact`, `agentPlatform.clearDecorations`, `src/extension.ts`) and the
`agentCliCommand`/`repoPath`/`detectionMode` settings must keep working **completely unchanged** —
Success Criterion "Signed-out on-demand check behaves exactly as it does today" is verified against
this task too, even though signing in isn't its main subject. Do not gate the existing command behind
a sign-in check.

**2. No new npm dependency for the HTTP client.** `vscode_extension/package.json` has zero runtime
`dependencies` today — `diffHunks.ts`/`markdown.ts` are deliberately dependency-free, mirroring
`agent_core/integrations/html_markdown.py`. VS Code 1.85+ bundles a Node runtime with global `fetch`
available; use that, not `axios`/`node-fetch`. This keeps the packaging story (`vsce package`) exactly
as simple as it is today.

**3. The credential lives in `vscode.SecretStorage`, never in `workspace.getConfiguration`.**
`context.secrets` (from `vscode.ExtensionContext`, available in `activate(context)`) is the only place
the PAT is stored — settings JSON is synced/shared and visible in plaintext, which is exactly what
[ADR 0020](../../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) rules
out. Use a fixed key, e.g. `"agentPlatform.pat"`.

**4. The base URL for the hosted API is a new setting, not a hardcoded value.** Add
`agentPlatform.apiBaseUrl` (string, default `""`) alongside the three existing settings in
`package.json` § `contributes.configuration`. Empty means "not configured" — the sign-in command
should refuse (with a clear message) rather than attempt a request to `""`.

**5. `GET /api/me` is the verification call, not a dedicated "ping" route — there isn't one.** After
storing the pasted PAT, immediately call `GET /api/me` with `Authorization: Bearer <token>`. A 200
confirms the token is live and returns the `Me` shape (`user_id`, `org_id`, `auth_mode`, `orgs`) used
to seed the entity-model types below. A 401 means the paste failed or the token was revoked — surface
that via `vscode.window.showErrorMessage`, don't store an unverified token.

**6. Mirror types, don't invent them.** `agent_monitoring/frontend/src/types.ts` is the entity model
this spec's Contracts section says to mirror (`Me`, `Org`, `Approval`, `Run`). Port the same field
names and types (TS `interface`, not a new schema) into a new `vscode_extension/src/types.ts` — this
task only needs `Me`, `Org`, and `Approval` (the ones the status-bar count and, in task 02, the inbox
consume); pull in `Run` when task 02 needs it, not preemptively.

**7. The status-bar count is exactly `GET /api/approvals?status=pending`'s array length — no
repo filtering.** Planned Scope item 3 says "same number as the web nav," and the web nav's badge is
an org-wide pending count (`04`'s item 6), not scoped to the current repo. Repo-scoped filtering is
the inbox panel's job (task 02), not the count's.

**8. Poll, don't invent a live transport here.** [05](../../05-command-center-fleet-view/spec-plan.md)
D2 (SSE vs. WebSocket vs. polling) is still open and unbuilt — this task must not depend on it. Poll
`GET /api/approvals?status=pending` on an interval (60s is reasonable; make it a `setInterval` you can
later swap for a push transport without touching callers) whenever a PAT is stored, and stop the
timer on sign-out.

**9. Re-check the baseline before your first edit.** `uv sync --extra dev --extra monitoring && uv run
pytest` — this task touches no Python, so the count should be unchanged from the last log entry, but
confirm rather than assume. For the TypeScript side there is no test suite (`vscode_extension/` has
none today, K7 — don't add one unasked); verification is a clean `tsc` compile plus the manual `curl`/
extension-host checks below.

---

## Steps

1. **`vscode_extension/src/types.ts` (new).** `Me`, `Org`, `Approval` interfaces, field-for-field
   matching `agent_monitoring/frontend/src/types.ts` lines 17–29 (`Approval`) and 55–67 (`Me`, `Org`).
2. **`vscode_extension/src/apiClient.ts` (new).** A small class/module wrapping `fetch` against
   `agentPlatform.apiBaseUrl`, attaching `Authorization: Bearer <token>` from `SecretStorage` on every
   call. Two methods needed by this task: `getMe()` → `Me`, `listPendingApprovals()` → `Approval[]`.
   Non-2xx responses throw with the response body's `detail` if present.
3. **`agentPlatform.signIn` command.** New entry in `package.json` § `contributes.commands` and its
   handler in `extension.ts`: `vscode.window.showInputBox` (password-masked, prompt explains "mint a
   token from the web Settings screen") → store in `context.secrets` → call `apiClient.getMe()` to
   verify → on success, start the status-bar item and polling (Step 5); on failure, show the error and
   do not store the token.
4. **`agentPlatform.signOut` command.** Clears the stored PAT (`context.secrets.delete`), stops the
   polling timer, disposes the status-bar item.
5. **Status-bar item.** Created in `activate(context)` but only shown once a PAT is present (check
   `SecretStorage` on activation — a prior session's token persists across VS Code restarts). Text:
   `"$(bell) N waiting"` where `N` is the last poll's pending count; clicking it is a no-op in this
   task (task 02 wires it to the inbox panel) — set `command: undefined` for now rather than pointing
   it at a panel that doesn't exist yet.
6. **`agentPlatform.apiBaseUrl` setting.** Added to `package.json` § `contributes.configuration`,
   same shape as the three existing entries.

---

## Evaluation Criteria

- [x] `npx tsc -p ./` (from `vscode_extension/`) compiles with zero errors — verified
- [x] `vscode_extension/src/types.ts`'s `Me`/`Org`/`Approval` fields match
      `agent_monitoring/frontend/src/types.ts`'s `Me`/`Org`/`Approval` field-for-field — verified by
      manual diff
- [x] **Verified at the `ApiClient` level, not through a live Extension Development Host** (no way to
      drive a VS Code GUI session in this environment — the same constraint prior Phase D sessions
      recorded for browser-driven checks). A real `hosted`-mode server was started (`AGENT_MONITORING_
      AUTH_MODE=hosted`, Alembic migrated to head, a user/org/PAT/pending-approval seeded directly via
      `db.py`), then the **compiled** `out/apiClient.js` was exercised from a Node script against it:
      `getMe()` returned the exact `Me` shape, `listPendingApprovals()` returned length 1 matching a
      direct `curl -H "Authorization: Bearer <token>" .../api/approvals?status=pending`, and a garbage
      token made `getMe()` throw `ApiError("Authentication required")` — i.e. exactly what
      `platformSession.ts`'s `signIn()`/`refreshCount()` call and branch on. The VS Code-side wiring
      (`showInputBox` → `secrets.store` → status-bar text) was **not** re-verified live and is
      confirmed by code reading only
- [x] **Code-reading only, not live-verified:** a garbage token's `signIn()` call throws before
      `context.secrets.store` is reached (see `platformSession.ts`'s `try`/`catch` ordering), so no
      token is persisted and no status bar appears
- [x] **Code-reading only, not live-verified:** `signOut()` deletes the secret and disposes the status
      bar; `restore()` (called once at `activate()`) only starts the status bar if `SecretStorage`
      already holds a token, so a restart with no stored token shows nothing
- [x] **Code-reading only, not live-verified:** `runChangeImpact`/`clearDecorations` and their
      registrations in `extension.ts` are byte-for-byte unchanged by this task — only new, additive
      registrations were appended after them
- [x] **Code-reading only, not live-verified:** `signIn()` checks `apiBaseUrl.trim()` and calls
      `showErrorMessage` before constructing an `ApiClient` when unset
- [x] `uv run pytest` — 77 passed before and after (Python side untouched by this task)

---

## Review Notes

The regression this task's own scope makes easy: gating the *existing* on-demand-check command behind
sign-in, or making `apiClient`/`SecretStorage` calls run even when no PAT is configured (which would
throw on every extension activation for a signed-out user, not just when the user asks to sign in).
Confirm activation is silent and cheap with no PAT stored.
