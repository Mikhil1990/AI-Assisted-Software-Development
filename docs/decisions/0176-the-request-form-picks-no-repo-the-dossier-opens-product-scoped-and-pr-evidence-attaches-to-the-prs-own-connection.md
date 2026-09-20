# 0176. The request form picks no repo; the dossier opens product-scoped from stored inputs; PR evidence attaches to the PR's own connection

**Status:** Accepted
**Date:** 2026-09-20
**Unit:** gap **G4d** ([unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `agent-context`
**Scopes:** spec [phase-b/49](../constitution/specs/phase-b/49-intake-opens-product-scoped/spec-plan.md)
**Builds on:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§2 (the dossier is product-scoped — **closed, not re-opened here**; this ADR moves the *front of the
pipeline* to where the storage already is),
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §1
(the persona computation's inputs), [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§1 (the intake contract is a write-up and a kind — no repo in it),
[ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)
§1/§2 (product-scoped stored inputs, no clone in the input path),
[ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
(§11 product-scoped from the mirrored corpus), [ADR 0143](0143-baseline-input-documents-identify-a-repository-by-remote-url-and-scan-root-never-by-connection-id.md)
(repository identity is the remote url — never a connection id),
[ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
(the hosted server reads per-run clones, never its own tree — unchanged), [ADR 0158](0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md)
(the whole mirrored corpus under a budget), [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§4 (the RICE score is advisory).
**Does not re-open:** the product-scoped dossier (ADR 0094 §2); the LLM-free level-1 join
(workflow 02 row 3); only humans ratify (ADR 0035); the hosted per-run-clone rule (ADR 0149);
hosted-only auth (ADR 0032); admin-assigned persona slots (ADR 0050).

## Context

The dossier has been keyed to the org's product since unit D8
([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §2) —
`db.create_dossier` takes `product_id` and has taken no repo column since
(`agent_monitoring/db_sqlite.py:1743`). The front of the pipeline never followed. Verified against
the code on **2026-09-20** (every anchor re-checked by this session):

- The intake route is still `POST /api/orgs/{org_id}/repos/{repo_id}/dossiers`
  (`agent_monitoring/api/_app.py:4288`). Its own comment (`:4312–4315`) admits `repo_id` is
  *"a reference, not the key"* — its only consumers are the `get_repo_connection` 404 check
  (`:4308–4310`), the open-dossier job's clone target in the argv (`:4336–4342`), and the bound
  session's `repo` label (`:4330`).
- `RaiseRequestModal.tsx` makes the requester **pick one repo** (state `:42–43`, submit `:79`) —
  a product decision made by whoever happens to be reporting the bug.
- The level-1 dispatch — the pass that *actually* decides which repos execute — is a pure join over
  the roster and **never reads the picked repo**: `compute_level_1_dispatch`
  (`agent_monitoring/level_1.py:97–157`) derives `repos` from `block_realizations` alone. A pick
  that disagrees with the roster changes nothing; a pick that agrees with it adds nothing.
- The `open-dossier` job (`agent_core/cli/dossier.py::cmd_open_dossier:29`) still clones **only the
  anchor connection** through `per_run_checkout` (`:76–88`), builds that clone's map, and runs
  Product Understanding against it (`:88`, `:115`). Since ADR 0136 §2 removed the §11/§10
  derivation, the clone's only remaining real consumers are the blast-radius score for the advisory
  RICE rescore (`:192–207`) and the PR diff for Incident Learning + Change Impact (`:100–105`,
  `:171`, `:181`).
- `_compute_and_store_required_personas` (`dossier.py:291–298`) reads the product profile but only
  **one** connection's mirrored docs and repo profile — the exact scope mismatch ADR 0135 fixed for
  sections 01/03/12, still live in the persona computation. The product-scoped loader it should read
  already exists: `product_import._load_product_inputs`
  (`agent_core/agents/product_import.py:680`), built by ADRs 0135/0158 for precisely this shape.
- When a PR url is given, Incident Learning + Change Impact run against the **anchor clone's** diff
  only — even when the PR lives in a different repository of the product.

So a product-scoped work object is opened by a repo-shaped form, read through a repo-shaped job,
and its PR evidence is pinned to a repo the PR may not belong to. This is gap **G4d**: the same
storage-scope/derivation-scope split as G4 and G4b, one layer further forward.

## Decision

### 1. The request form picks no repo, and the route loses `{repo_id}`

`RaiseRequestModal` drops the repo selector; the intake contract is ADR 0104 §1's pair — a
write-up and a kind — plus the optional PR url. The route changes shape:

`POST /api/orgs/{org_id}/repos/{repo_id}/dossiers` → **`POST /api/orgs/{org_id}/dossiers`**

No deprecated alias: the SPA's `RaiseRequestModal` is the route's only caller, and a path that
carried a repo the row does not hold would keep the lie in the public surface. The server chooses
no "technical anchor" either — that option existed only while the route still needed a clone
target, and §2 removes the clone. A request raised before any repo is connected opens normally:
the level-1 dispatch over an empty roster is the existing no-match path, honestly labelled.

The route keeps: membership-not-admin (`_require_org_membership`), the `work_kind` 422, the
server-resolved `product_id`, the 1:1 session, and the enqueue. The session's `repo` label becomes
the product's name — the session belongs to the product's work, not to a repository's.

### 2. The open-dossier job reads stored product-scoped inputs; the default path clones nothing

`cmd_open_dossier` stops cloning the anchor connection and stops running Product Understanding
against a tree. The default path (no PR url) performs **zero clones, zero maps, zero LLM calls**:
the product baseline sections 01/03/12 it used to draft are already derived product-scoped by
ADRs 0135/0158/0136's DB-side passes — redrafting them per dossier open was the exact churn those
ADRs exist to stop, and the dossier's `pending_review` section state points at the stored rows.

The R19 per-run clone machinery (`agent_core/cli/_clone.py::per_run_checkout`) is untouched and
stays for the jobs that genuinely need a tree: level-2 planning, and §4's PR-evidence path below.

### 3. `compute_required_personas` reads the product roster and every connected repo's profile

The persona computation's inputs become product-scoped, matching ADR 0100 §1's own wording: the
product profile, the **whole mirrored corpus under the ADR 0158/0161 budget** (via
`_load_product_inputs`' selection, not a per-connection slice), and **every** connected repo's
stored materialized profile (ADR 0097 §3), each labelled with the repository it describes. The
computation stays over-inclusive, human-ratified at the level-1 gate, never self-applied, and
best-effort fail-open — a missing model still leaves an empty proposed set and never blocks the
dossier open.

### 4. PR-diff evidence attaches to the PR's own connection

A pull request lives in exactly one repository. When a request carries a PR url, the PR's
connection is resolved by matching `parse_pr_url`'s `owner/repo` against
`repo_connections.remote_url` — ADR 0143's identity rule, never a connection id guessed from a
route parameter. Resolution happens in the route (fail fast: a PR whose repository is not connected
is a named `404`, never an orphan job); the job re-verifies and proceeds.

The job then clones **that** connection through the unchanged R19 per-run checkout, fetches the
diff from it, and runs Incident Learning + Change Impact against it — today's sequence, moved to
the only repo that owns the diff. When a clone exists, the blast-radius score is computed from its
map and the advisory RICE rescore reads it, exactly as today. Repos with no PR of their own keep
§10/§11 in `waiting_for_pr` — a per-product state, honestly per-PR evidence.

### 5. The dossier row keeps no anchor-repo field

There is none today (verified — `create_dossier` carries `product_id`, `pr_url`, the work-request
fields, and nothing else) and none is added. The PR's resolved connection is **derived** from the
stored `pr_url` at run time, never stored as a second copy that can fall out of step with the
mirror. This decision is what makes §1's route shape change the *only* API surface change; the
`map/05` §1 and §2 rows, the `map/04` route note, the `map/01` invoked-by row, workflow 02 rows 1–2
and workflow 03 A1/A2 are the reconcile set, carried by spec phase-b/49's task files.

### 6. The no-PR blast-radius loss is accepted, stated rather than softened

With no PR url there is no clone, no map, and therefore **no blast-radius score at open**: the
`feature_scope` card renders without the risk input until level-2 planning computes against each
repo's own index (or until a PR path supplies one). Accepted deliberately, by the product owner
(2026-09-20): the score is advisory (ADR 0102 §4), and keeping a per-request tree read to feed one
advisory number is the clone cost this ADR exists to remove.

## Rejected alternatives

- **The user keeps picking a repo, relabelled advisory.** Rejected: an input that changes nothing
  is not advisory, it is decorative — and when it *does* change something (the clone target) it
  pre-empts the level-1 gate that ADR 0094 §1 makes the repo-decider.
- **The server picks a technical anchor repo as the clone target.** Rejected the moment §2 held:
  an anchor with nothing anchored to it is one more lie in the route, and "first connected repo"
  would make behaviour depend on `created_at` ordering.
- **Clone every connected repo on every open.** Rejected: N per-run clones per request to
  re-derive what ADRs 0135/0136 already derive DB-side from stored inputs. Cost without truth.
- **Keep attaching PR evidence to the anchor clone's diff.** Rejected: once the anchor is gone it
  is not even definable, and before that it read the wrong repository's diff for any PR outside
  the picked repo.
- **Keep the old route as a deprecated alias.** Rejected: one SPA caller moves in the same task;
  carrying both paths keeps the repo-shaped surface in the public contract for no reader.
- **Keep a lightweight anchor clone when no PR is given, to preserve the open-time blast-radius
  score.** Rejected by the product owner (2026-09-20) — §6.
- **Store the resolved PR connection on the dossier row.** Rejected: a second copy of a fact
  derivable from the stored `pr_url` (ADR 0143's identity rule) that can disagree with the mirror.
  Derived at run time, never stored.

## Consequences

- **One API surface change, named (K3):** the intake route's path changes shape and the old route
  is deleted. The SPA is updated in the same task; no other caller exists (verified — `map/05` §2
  lists no CLI or webhook caller for this route).
- **The `open-dossier` subcommand's argv narrows:** `--repo-url`, `--scan-root` and
  `--connection-id` (as an anchor target) leave; `--org-id`, `--dossier-id`, `--pr-url` and
  `--initiated-by` stay. The bare `--repo-url` no-connection invocation path is deleted with them.
- **An open costs no clone and no map in the default path** — materially cheaper, and the last
  per-dossier tree read left of ADR 0135's original target is gone.
- **The persona computation stops ignoring all but one repository's documentation** — the same
  fix G4 applied to the description, applied to the staffing seed.
- **The session and run records' `repo` label becomes product-scoped** where no PR names one.
- **No migration.** No dossier column, no table; the route is not persisted state.
- The docs reconcile set (map/01, map/04, map/05, workflow 02 rows 1–2, workflow 03 A1/A2) moves
  with the build, per spec phase-b/49's task files — this ADR decides; those rows describe today's
  code until the code changes.
