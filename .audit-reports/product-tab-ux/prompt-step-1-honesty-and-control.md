# Step 1 — the Product tab tells the truth, and its controls work (session prompt)

**Session declaration:** stream `frontend-ux`. Code lane — this is `/tech-change`, so run that skill and follow its docs → code → docs loop. **Local VS Code only** (the graph and the docs-sync hooks must be present). Ends in working code, a verified checkpoint per item, and a closed loop (CLAUDE.md §9).

**This is not a redesign.** Nothing here changes layout, spacing, colour or the shape of the parts tree — that is Step 2, a separate session. If you find yourself moving a card or restyling a row, stop: you are in the wrong session.

---

## Scope — nine findings, three files

| File | What you touch |
|---|---|
| `agent_monitoring/frontend/src/pages/Product.tsx` | per-panel error state, the five-state questions message, the re-run button, the tree's zero-result and busy handling |
| `agent_monitoring/frontend/src/pages/understanding.ts` | one derivation bucket for "we don't know yet because the fetch failed" |
| `agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx` | the editable repo count and its validation |

**SPA-only.** No Python, no migration, no new API route, no new stored field. If an item seems to need one, you have mis-scoped it — say so and stop rather than adding it.

**Source of truth for every claim below:** `.audit-reports/product-tab-ux/2026-09-17-product-tab-and-connect-repo.md`. Findings are cited by their IDs. Read that report first; it carries the file:line for each one.

---

## Read before you write

1. `CLAUDE.md` §3 (guardrails, load order) and §9 (session close).
2. The review report above — at minimum D1, D2, D3, D5, D6, D8, D9, D11, D13.
3. `docs/status/frontend-ux.md`, the **last two entries only** — the 2026-09-17 review and the 2026-09-17 Step 0 decision entry. Use the generated index and `sed`; do not read the whole file.
4. ADRs **0139** (Settings repos = declare/connect/read), **0141** (understanding re-runs on a click or a new repo, never on a push), **0142** (the tree, and the honest empty state that is the standard for all of this).
5. `docs/constitution/product/map/05-surface-map.md` — the rows for `GET /api/orgs/{org_id}/runtime-config` and `PUT /api/orgs/{org_id}/expected-repo-count`, so you confirm for yourself that nothing below needs a new surface.

---

## What is already decided — do not re-open

- **The re-run trigger gets the cheap fix only** (Step 0, decision 1). An always-available *Re-run understanding* for an admin. **A "your answers are newer than the last run" badge is explicitly not being built** — it needs a new stored field, which is a K1 seam with its own ADR. Do not add it, do not approximate it client-side from timestamps you happen to have.
- **`POST /api/products/{id}/understanding` already exists and is admin-gated.** You are changing which control calls it, not adding a route.
- **`PUT /api/orgs/{org_id}/expected-repo-count` already exists, is admin-gated, and both store paths are upserts** (`db_sqlite.py:1935`, `db_postgres.py:2965`). D2 is a UI gate and nothing else. Do not touch the route or the store.
- **ADR 0144's `409` guard and the read-only brain view are NOT in this session.** They are decided and queued, but they are Python plus a new view, and pairing them with this list is how the second half ships unverified. Leave `VisionSections.tsx` and every `.py` file alone.
- **Repos are identified by `remote_url`, never by connection id** — correct and deliberate (unit X3). Do not "fix" it.
- **An empty parts tree means missing data, not a render bug** (ADR 0142). Do not diagnose one as the other.

---

## The nine items

Do them in this order — the first is the pattern the next two reuse.

### 1. D1 — every failed fetch says so, instead of claiming a fact `the big one`

`Product.tsx` has **eight** `.catch(...)` handlers that discard a rejection. Four of them turn a failure into a confident, wrong statement:

| Call | What a failure currently claims |
|---|---|
| `fetchProductQuestions(pid).catch(() => setQuestions([]))` | "No open questions." |
| `fetchRepoConnections(orgId).catch(() => undefined)` | "No repository is connected yet." + a *Connect a repository* button |
| `fetchRuntimeConfig(orgId).catch(() => undefined)` | the whole "Your repos" card silently disappears |
| `ensureOrgProductProfile(orgId).catch(() => undefined)` | "Architecture description" spins forever |

The other four (`fetchApprovals`, `fetchOrgMembers`, `reloadRoster`'s two, `loadOnboarding`) degrade quietly but still silently.

**Do:** give each panel an error state it owns, set in its own `catch`, rendered by the panel itself. **Reuse the pattern already in this file** — `ArchitectureDescription` already does `error ? <ErrorState/> : !rows ? <Loading/> : rows.length === 0 ? <empty> : <content>`. Apply that three-way shape everywhere a panel can be empty, loading or broken. Do not invent a second pattern, and do not hoist everything into one page-level banner — panel-local is the point.

**Criterion:** `grep -c "catch(() => undefined)\|catch(() => set.*(\[\]))" Product.tsx` returns **0** for any handler whose failure a user could mistake for a fact. Every panel that can render an empty state can also render an error state, demonstrably — name each panel and the branch that shows it.

### 2. D5 — the stage strip stops stalling silently

`understanding.ts`'s `neverRun` requires `c.checklist != null`. A repo whose `loadOnboarding` fetch failed lands in **none** of `succeeded`/`inFlight`/`failed`/`neverRun`, so `scannedState` falls to `"current"` and `nextAction` falls to `{kind:"none"}` — no button, no error, forever.

**Do:** carry the failure (from item 1's `loadOnboarding` error state) into the derivation and give it a bucket that renders something actionable. Keep `understanding.ts` **pure** — it takes already-fetched data and fetches nothing. That constraint is load-bearing; do not break it.

**Criterion:** with a repo whose checklist is in the new error state, the strip renders a reason and an action, not "in progress / Not read yet". Show the branch.

### 3. D8 — a parts-tree save reports where you are looking

`actionError` renders under `PageHeader`; the tree is the fourth card down and scrolls in its own box, so a `403`/`422` on a label change is invisible. There is also no success feedback, and `busy` greys the entire tree for a one-row save.

**Do:** render the parts card's errors inside the parts card (the shape `QuestionCard` already uses — it keeps its own `error` and shows it locally). Scope the disabled state to the row being saved, not the whole tree.

**Criterion:** a rejected label save shows its message inside the parts card without scrolling; the other rows stay interactive.

### 4. D2 — the repo count can be changed `one-way door, highest user impact`

`ReposSection.tsx` renders `DeclareRepoCount` **only while `declared === null`**. Once set, there is no path to change it — and `repos_readiness`'s `all_read` needs `connected >= declared`, so an over-declaration permanently gates "Questions for you" with no way out. This is the defect the user actually hit.

**Do:** show the declared count with a way to change it, revealing the same form pre-filled. Reuse `updateExpectedRepoCount`. Admin-only, matching the route's own 403 — a member sees the number, not the control.

**Criterion:** set the count to 3, then change it to 1, and `GET /api/orgs/{org_id}/runtime-config` returns `expected_repo_count: 1`. Show the response.

### 5. D3 — the repo-count form stops failing silently

`handleSubmit` does `if (!Number.isInteger(n) || n < 1) return;` — a bare return before any request or message. `1.5`, `abc` or a pasted space make *Save* do nothing at all.

**Do:** say what is wrong, or disable *Save* on the same predicate the submit checks. One or the other, not a half of each.

**Criterion:** entering `1.5` produces a visible response. State which of the two you chose and why.

### 6. D13 — "Questions for you" says which of five states it is in

`!allRead` renders one sentence covering five distinguishable situations: gated by `all_read` (often item 4's fault); every repo read but the understanding pass never ran; the pass ran and had none; the pass failed; or the fetch failed (item 1 fixes that one).

**Do:** separate at least *gated* from *read-but-never-understood*. **You already have what you need** — `repos.all_read` and `last_understood_at` are both on the runtime-config payload (`_app.py:626-628`). No new field. Say "3 of 4 repositories read" with a link to Settings, or "read — no questions worked out yet" with the re-run control from item 7.

**Criterion:** name each state and the exact string it renders. Five states, five distinguishable outcomes (two may share wording if you justify it).

### 7. D11 (cheap half) — a person can apply their answers

Today `startUnderstanding` is reachable from exactly one control: the button inside `CodeChangedBanner`, which renders only when `code_changed_since_understood` — a flag computed from `last_reindexed_at` vs `last_understood_at`, i.e. **code, never answers**. So a person answers every question and no control exists to apply them.

**Do:** make *Re-run understanding* available to an admin regardless of that flag, with copy that names what it uses ("uses your answers and the current code"). **Do not end up with two buttons doing the same thing** when the code-changed banner is also showing — decide which owns it and say so. Keep the existing job polling (`rerunButtonLabel`, the `fetchJob` effect) — that part works; do not rewrite it. A member still sees the existing "An admin can re-run this." sentence.

**Criterion:** with `code_changed_since_understood` false, an admin can still start a run and watch it reach a terminal state. Show the job status transition.

### 8. D6 — filtering to nothing says so

`searchMatch` matches only `kind === "folder"`, so typing the repo name (the first row on screen) or a typo empties the tree with no explanation — against ADR 0142's own standard.

**Do:** render `No folders match "<term>"` when the filter is non-empty and nothing matched. Leave the match predicate alone unless you can justify widening it.

### 9. D9 — *Expand all* / *Collapse all* stop being blocked by a save

Both take `disabled={busy}`, and `busy` is the save flag. A view operation blocked on a network write. Remove the gate.

---

## Verify — external signal only, per checkpoint

Do not batch these to the end. Item 1 is the pattern; verify it before item 2 uses it.

```bash
cd agent_monitoring/frontend
npx tsc --noEmit          # must exit 0
npx vitest run            # baseline: 8 files, 60 tests, all passing — must not regress
```

**`pytest` is not required** — this session touches no Python. Say so rather than running it and reporting a number you did not change.

**Open the app and look at it.** Prior sessions on this surface closed with "the page was not opened in a browser", and that is exactly how D1, D2 and D11 shipped. Use `/run`. At minimum, see with your own eyes: the repo-count change (item 4), one panel in its error state (item 1), and the re-run button starting a job with the code-changed banner absent (item 7). A screenshot beats a claim. **If you genuinely cannot run it, say which items are unverified and why — do not let them pass silently.**

---

## Guardrails

- **K7 — do not add tests.** This surface has none, and that is real debt (the whole of U1–U4 is untested), but adding them is the user's call. **Ask at the end; do not add them uninvited.**
- **K8 — do not commit, push or open a PR.** N18 — no branches, work lands on `main`.
- Do not touch anything between `<!-- BEGIN/END GENERATED -->` markers.
- If an item turns out to need a new stored field, route or migration: that is a K1 seam. Stop, name it, do every other item, and raise it.

## Close the loop

1. Reconcile every doc section the `docs_sync` hook names — that list is the reconcile set, not a suggestion.
2. **One** dated entry in `docs/status/frontend-ux.md` (stream `frontend-ux`). Not the implementation log, not `direction-wedge.md` — no direction changed.
3. If a surface or contract changed, update the matching `map/` row. (It shouldn't — this is SPA-only. If it did, ask why.)
4. State plainly, to the user and in the ledger, anything you could not verify.
