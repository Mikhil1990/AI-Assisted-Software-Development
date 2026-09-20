# Spec Plan: The intake opens product-scoped — no repo picker, no anchor clone, PR evidence on the PR's own connection

**Status:** `built` · 2026-09-20 · no migration; two grouped tasks in one sitting — governing ADR 0176 (gap G4d) · not verified: no live two-repo PR-path walkthrough (the PR path — per-run clone, diff, IL + CIA, blast radius — was not exercised end to end; only the route-side resolution/404, the argv and the no-PR job path were run); no new tests (K7)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** gap **G4d** — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) § *Cross-cutting gaps still open* · **Stream:** `agent-context`
**Depends on:** the product-scoped derivation passes (`agent_core/agents/product_import.py::_load_product_inputs` / `derive_product_sections_from_inputs`, ADRs 0135/0136/0158/0161), the R19 per-run checkout (`agent_core/cli/_clone.py::per_run_checkout`), the level-1 dispatch join (`agent_monitoring/level_1.py::compute_level_1_dispatch`), and the work-request intake built by phase-d/23 (`tasks/02`/`tasks/03`).
**Governing ADR:** [0176](../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
(read in full before any task). Also binding:
[0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md),
[0097](../../../../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md),
[0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md),
[0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md),
[0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md),
[0135](../../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md),
[0136](../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md),
[0143](../../../../decisions/0143-baseline-input-documents-identify-a-repository-by-remote-url-and-scan-root-never-by-connection-id.md),
[0149](../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md),
[0158](../../../../decisions/0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md).

---

## Why this spec exists

The dossier has been product-scoped since ADR 0094 §2, but everything in front of it still behaves
as if a request belongs to one repository: the intake route carries a `{repo_id}` path parameter its
own row has nowhere to store, the request form silently defaults to the first connected repo, the
`open-dossier` job clones and maps that one repo to derive sections that are already derived
product-scoped by ADRs 0135/0158/0136, the persona computation reads one connection's documentation
slice instead of the product's corpus, and PR evidence is pinned to the picked anchor even when the
PR lives in another repository of the product. This spec moves the front of the pipeline to where
the storage already is. [ADR 0176](../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
is the decision record; this spec is its build order.

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| 1 | ~~What the user picks when raising a request (drop the picker vs relabel advisory)~~ | closed — ADR 0176 §1 (user confirmed 2026-09-20: drop the picker; no server-chosen anchor either) |
| 2 | ~~What the open-dossier job reads (skip the anchor clone vs clone every repo)~~ | closed — ADR 0176 §2 (user confirmed 2026-09-20: skip the clone; the no-PR blast-radius loss is accepted, §6) |
| 3 | ~~What feeds `compute_required_personas` (product roster + all repos' profiles vs anchor clone)~~ | closed — ADR 0176 §3 |
| 4 | ~~What PR-diff evidence attaches to (the PR's own connection vs the anchor)~~ | closed — ADR 0176 §4 |
| 5 | ~~Does the dossier row keep an anchor-repo field; does the route change shape~~ | closed — ADR 0176 §5 (user confirmed 2026-09-20: no anchor field — there is none today; route drops `{repo_id}` outright, no deprecated alias) |

**No open rows.**

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | **The intake route is `POST /api/orgs/{org_id}/dossiers`** — body `{request_text, work_kind}` required, `{pr_url}` optional; membership-not-admin, the `work_kind` 422, the server-resolved `product_id`, the 1:1 `db.open_session` and the `open-dossier` enqueue all unchanged. The old route `POST /api/orgs/{org_id}/repos/{repo_id}/dossiers` is **deleted, no alias**; the `get_repo_connection` 404 check goes with it. `404` on this route now means only one thing: the PR's repository is not connected (VD4). |
| **VD2** | **The request form has no repo input of any kind.** `RaiseRequestModal.tsx` drops the `repos`/`repoId` state, the `fetchRepoConnections` call and the "No repo is connected yet" guard; `api.ts::openDossier` loses its `repoId` parameter and posts to `/orgs/{orgId}/dossiers`. A request may be raised with zero repos connected — the level-1 dispatch over an empty roster is the existing no-match path, honestly labelled. The `agent-platform:raise-request` event carries no `detail` today (only `Nav.tsx:132` dispatches it) and stays detail-less. |
| **VD3** | **The `open-dossier` job's default path (no `pr_url`) clones nothing, maps nothing, calls no model.** It reads the stored product baseline sections (already derived product-scoped by ADRs 0135/0158/0136's DB-side passes — never re-derived here), sets the dossier's §01/§03/§12 state to `pending_review` against those rows, computes the persona set per VD6, writes the run record, and leaves §10/§11 at `waiting_for_pr`. `--repo-url`, `--scan-root` and `--connection-id`-as-anchor leave the argv; `--org-id`, `--dossier-id`, `--pr-url`, `--initiated-by` stay. The bare `--repo-url` no-connection clone branch is deleted. |
| **VD4** | **The PR's connection is resolved from the PR url, at the route, before enqueueing.** `parse_pr_url`'s `owner/repo` is matched against `repo_connections.remote_url` (ADR 0143's identity rule — never a connection id from a path parameter). No matching connection ⇒ `404` naming the unmatched repository — fail fast, never an orphan job. The job re-verifies the same resolution worker-side before cloning. A PR url that fails to parse keeps today's behaviour (the job errors, the dossier shows it). |
| **VD5** | **With a `pr_url`, the job per-run-clones the PR's own connection** (the unchanged R19 `per_run_checkout` machinery), fetches the diff from that clone, and runs Incident Learning + Change Impact against it — today's sequence, right repo. The blast-radius score is computed from that clone's map and the advisory RICE rescore reads it exactly as today. Other repos' §10/§11 stay `waiting_for_pr` — per-product rows, per-PR evidence. |
| **VD6** | **`compute_required_personas` is fed product-scoped inputs:** the product profile, the whole mirrored corpus under the ADR 0158 budget as selected by `product_import._load_product_inputs` (never a single connection's slice), every connected repo's stored materialized profile (ADR 0097 §3) each labelled with its repository, plus the request text and kind. Over-inclusive, human-ratified at level-1, never self-applied (ADR 0100 §3), best-effort fail-open — a missing model leaves an empty proposed set and never blocks the open. The LLM config resolves from the hosted worker's own environment (the same DB-direct shape `derive_product_sections_from_inputs` runs in), never from a clone. |
| **VD7** | **No migration.** The `dossiers` row gains no column; the PR's resolved connection is derived from the stored `pr_url` at run time, never stored. The bound session's `repo` label becomes the product's name where no PR names a repository; the run record's `repo` field follows the same rule. |
| **VD8** | **The no-PR blast-radius loss is accepted** (user, 2026-09-20; ADR 0176 §6): with no PR there is no score at open. Nothing may fake one — no stale-row read, no product-level substitute, no placeholder number on the `feature_scope` card. Advisory only (ADR 0102 §4). |
| **VD9** | **The docs reconcile set moves with the build, in `tasks/02`:** `map/05` §1's `open-dossier` row and §2's intake route row and the §7 summary line, `map/04`'s route note, `map/01`'s invoked-by row, workflow 02 rows 1–2, and workflow 03 A1/A2. Status ledgers (`backend-ui.md`) get a dated build entry, not a rewrite. |

## Existing System Fit — reuse, never duplicate

- **`product_import._load_product_inputs`** (`agent_core/agents/product_import.py:680`) — the
  product-scoped loader ADR 0135 built: roster + every connection's mirrored docs under the
  ADR 0158 budget + profile answers + clarifications, stable sort at the loader. The persona
  computation reads its output; no second loader is written (N10).
- **`agent_core/cli/_clone.py::per_run_checkout`** — the R19 clone machinery, reused unchanged for
  VD5's PR path.
- **`integrations/github_pr.py::parse_pr_url`** — the PR url parser; the new resolution joins its
  `owner/repo` to `repo_connections.remote_url`.
- **`level_1.compute_level_1_dispatch`** — untouched. It already decides repos from the roster;
  nothing in this spec adds an input to it.
- **`cmd_open_dossier`'s run-record, session-link, section-state and persona-store plumbing** —
  the writes stay; only the clone-and-derive front falls off.
- **`store_dossier_proposed_personas`** (`_helpers.py:1470`) — unchanged writer.

## API Contract

| Route | Change |
|---|---|
| `POST /api/orgs/{org_id}/dossiers` | **New** (replaces the repo-scoped intake). `{request_text, work_kind}` required, `{pr_url}` optional → `201` dossier. `404` only when a given PR's repository is not connected (VD4). `422` unknown `work_kind` (unchanged). |
| `POST /api/orgs/{org_id}/repos/{repo_id}/dossiers` | **Deleted.** No alias (VD1). |
| Every other dossier route | Unchanged — `GET /api/dossiers/{id}`, level-1, gates, packets and closes are all out of scope. |

## Data Changes

None (VD7). No migration, no new table, no column.

## Infra/Operational Requirements

None. No new queue, schedule, poller or worker (ADR 0068 unchanged); the job stays one
`agent-cli open-dossier` subprocess invocation in `JobWorkerPool`.

## Risks

- **The route change is the API surface change** — safe only because the SPA is the route's sole
  caller (verified against `map/05` §2 and the frontend tree). If a task finds another caller,
  stop and record it, do not alias.
- **The PR→connection match is exact-string on `remote_url`.** A PR from a renamed or transferred
  repository resolves to nothing and gets the named `404` — an honest failure, preferred over a
  fuzzy match that clones the wrong tree.
- **Sections 01/03/12's `pending_review` state now points at rows the open path did not write.**
  That is the point (they are product-scoped), but a product whose derivation has never run shows
  the not-yet-drafted state — the truthful absence ADR 0136 §Consequences already accepted.
- **Existing tests that POST the old route or call `cmd_open_dossier` with `--repo-url` must move
  with the change.** Count them before starting (see tasks/01's Before-you-start).

## Implementation Plan

Two task files, in dependency order, one session each:

1. **[tasks/01](tasks/01-backend-intake-route-and-open-dossier-job.md)** — the route shape change,
   the PR→connection resolution, the `open-dossier` job rewrite (VD1, VD3–VD7). No migration, no
   SPA.
2. **[tasks/02](tasks/02-spa-form-and-docs-reconcile.md)** — the SPA form (VD2), the docs
   reconcile set (VD9), close the loop.

## Constitutional Alignment

The dossier's product scope is ADR 0094 §2 and is not re-opened — this spec only finishes what
that decision started (S15's "reuse what exists": the loaders, the clone helper, the dispatch join
are all reused, and no new module is created — A5). The level-1 join stays LLM-free; only humans
ratify; the hosted server keeps reading per-run clones for the one path that needs a tree (ADR
0149); nothing here polls. The route change is the named K3 surface change, carried by the
governing ADR. No tests are added unless the user asks (K7); the existing suite is the external
signal.

## Review Notes — the regressions a naive reading passes

1. **The old route must be deleted, not shadowed.** A grep for the old path returning a live route
   definition is a failure, not a deprecation.
2. **The default path must not quietly keep a clone "for safety".** Zero `per_run_checkout` calls
   when no `pr_url` is given — verify by grep, not by reading the docstring.
3. **The PR path must clone the PR's connection, not "the" connection.** A two-repo product whose
   PR lives in the second repo is the regression test case (run-level, manual — no new test file,
   K7).
4. **The persona computation must not fall back to a single connection's slice when the product
   loader returns multiple repos.** Feeding `_load_product_inputs`' output is the whole change;
   a per-connection loop that keeps only the last repo's docs reproduces G4's original bug one
   layer up.
5. **The 404 for an unresolvable PR is named, never generic.** The message names the `owner/repo`
   that matched no connection (VD4).
6. **`waiting_for_pr` semantics are unchanged** — a no-PR dossier still reaches it; a PR on one
   repo never un-sets another repo's rows (there are no per-repo rows to un-set).
7. **The session's `repo` label change is cosmetic, never structural** — `db.open_session`'s
   signature is untouched; only the label string passed changes.
8. **No migration may be added "while we're here".** VD7 is closed; a schema diff in this spec's
   diff is a re-opened decision.
9. **Both DB backends** — any store-function touch (none is expected) would need `db.py`,
   `db_sqlite.py` and `db_postgres.py` together (A7). Expected: zero store-function changes.
10. **No tests added** (K7) — verification via the existing suite plus the named commands in the
    task files. Existing tests touching the changed surfaces are *moved*, not grown.

## Start here

**One combined session, `tasks/01` + `tasks/02` in order** — authorized by the product owner
2026-09-20. Legal because the spec has **no migration** (the one-migration-per-session rule is
trivially met); the binding condition stands: **tasks/01's Evaluation Criteria are verified in
full, with real signals, before any tasks/02 work begins.** Splitting back into two sessions at any
point is allowed; combining them is not licence to blur the seam between them.

| Session | Task | Stream | Delivers |
|---|---|---|---|
| 1 | [tasks/01](tasks/01-backend-intake-route-and-open-dossier-job.md) | `agent-context` | `POST /api/orgs/{org_id}/dossiers`, old route deleted, PR→connection resolution, the `open-dossier` job rewrite (no anchor clone; PR's-own-connection evidence; product-scoped persona inputs) |
| 1 (same sitting) | [tasks/02](tasks/02-spa-form-and-docs-reconcile.md) | `agent-context` | `RaiseRequestModal` without the repo input, `api.ts::openDossier` repointed, the map + workflow reconcile set, the dated ledger entries |

A Mode B session here is spec-lane: its diary entry goes to
`docs/status/phase-b-implementation-log.md` (one per task as it completes), naming the stream —
never to the stream ledger (ADR 0066; §10).
