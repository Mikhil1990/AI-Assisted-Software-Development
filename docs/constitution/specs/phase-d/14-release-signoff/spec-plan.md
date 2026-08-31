# Spec Plan: Release Sign-off — §07 Deployment View and §11 Risks, accountable to SRE/Ops

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D4 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d4--release-sign-off-07-deployment-view-11-risks). Independent of D5/D6/D7/A6.
**Depends on:** [phase-d/10](../10-baseline-object-and-section-entity/spec-plan.md) (unit D1 —
`baseline_sections`, `section_ratification` gate, `ratify_baseline_section`) and
[phase-d/12](../12-staleness-propagation/spec-plan.md) (unit D3 — `recompute_section_staleness`,
already fires on any version-bumping section, no change needed). **Consumes**, read-only:
`agent-cli infra-audit` / `InfrastructureAgent` (unit R6, phase-b/21) and `agent-cli sre-digest` (unit
R10, phase-b/25, `audit_reports(kind="reliability")`).
**Governing ADRs:** [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(the ratification mechanism this reuses verbatim), [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, not enforced), [ADR 0063](../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)
(`org_personas`, admin-substitute), **new this session:**
[ADR 0073](../../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
(§11's reliability digest attaches to the gate, never merges into the section's text),
[ADR 0074](../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md)
(an `sre_ops`-persona `section_ratification` gate is approver-gated like `cloud_change`).
[product-vision.md §6.4](../../../../vision/product-vision.md), [`blocks/sre.md` § Seam](../../../../architecture/blocks/sre.md).
**Status:** `built` · 2026-09-01 · unit D4 · tests 343 · stream `agent-context` · [ADR 0073](../../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md), [ADR 0074](../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md). `tasks/01` implemented and verified — see [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md), entry "phase-d/14 (unit D4), tasks/01".

---

## Start here

- **What this delivers, in one sentence:** an SRE/Ops sign-off on §07 (Deployment View) and §11
  (Risks) persists as a `section_ratification` gate exactly like D1 built for 01/03/12/10 — but
  restricted to the org's assigned `sre_ops` holder (or the admin substitute) — and, because D3's
  staleness propagation already fires on any version-bumping section write, a later amendment to
  either section automatically returns it to that signer's queue as stale with no new code.
- **Read before writing anything:** [ADR 0047 §5](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
  (the ratify path this extends), [ADR 0063](../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)
  in full (`_resolve_cloud_change_assignee`, `_require_cloud_change_approver` — this spec generalizes
  both), [ADR 0073](../../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
  and [ADR 0074](../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md)
  (both new this session — the two shape decisions this spec is built on), `agent_monitoring/staleness.py`
  in full (nothing here changes it — know why before touching anything near it),
  `agent_core/baseline_deriver.py` (why §07 does **not** join `BASELINE_SECTIONS` — this spec's §07
  path is deliberately a sibling, not an extension, of that module), `blocks/sre.md`, this spec's
  **Review Notes**, the last two entries of [direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline:** record `uv run pytest` before the first edit. `uv run alembic heads` → this
  spec's migration (§07 needs none; the `audit_reports.repo_connection_id` addition, if scoped in,
  takes the next free revision).
- **Task split:** one file — [`tasks/01`](tasks/01-release-signoff.md). Everything here is additive
  wiring over already-built mechanisms; no new table for the sign-off object itself.
- **Out of scope (named so a task does not drift):** any joint/atomic "release approved" object
  spanning both sections (Verified Decision VD4 below — rejected, ADR 0047 already ruled out a
  whole-baseline version); any change to `recompute_section_staleness` or the `stale`/`delta` machinery
  (D3 already covers 07/11 the same as every other section — nothing here is section-specific); adding
  `07` to `BaselineDeriver.BASELINE_SECTIONS` or writing a new prompt pair (VD1 — rejected, infra-audit's
  existing narrative is reused as-is); merging the reliability digest into §11's derived `text` (ADR
  0073); gating any `section_ratification` persona other than `sre_ops` (ADR 0074); a dedicated
  "release readiness" screen (the existing `BaselinePanel` already lists every section generically —
  §07 simply appears in it once posted).

---

## Problem

[product-vision.md §6.4](../../../../vision/product-vision.md): "getting a built feature deployed and
adopted … is the same three capabilities [as building it], run over the sections that describe how the
system *runs*: 07 Deployment View and 11 Risks, accountable to SRE / Ops … A release sign-off is a
ratification like any other, so it goes stale the same way."

Everything the sentence needs already exists except two things:

1. **§07 has no `baseline_sections` row, ever.** `BaselineDeriver.BASELINE_SECTIONS = ("01","03","12","11","10")`
   — §07 was excluded when D1 was scoped because no built agent drafted it yet (ADR 0047 §4). Track C
   (R6) now does — `agent-cli infra-audit` already narrates a §07-shaped Markdown digest, it just never
   reaches `baseline_sections`.
2. **§11 already has a row, but the reliability digest that ought to inform its release sign-off lives
   in `audit_reports(kind="reliability")`, a separate table on a separate cadence** (`blocks/sre.md`'s
   named seam — "R10 builds none of that … D4 is unbuilt").

Both the ratify object and its staleness behaviour are D1/D3, already built and unmodified by this
spec — this is deliberately a small, almost entirely wiring-shaped unit.

## Planned Scope

| # | Requirement | Notes |
|---|---|---|
| 1 | `agent-cli infra-audit` gains an opt-in `--report-baseline` flag: when set, compute a deterministic `input_digest` from the same `findings` dict already built (`{cloud, inventory, drift}` — the structured read, never the LLM narrative), and POST to `report-baseline --arc42-section 07 --text <narrative> --produced-by track-c:infrastructure --input-digest <hash>` | opt-in keeps infra-audit's existing default behavior (Activity only, no gate) unchanged for every other caller; the input-digest reuses `upsert_baseline_section`'s existing no-op-on-matching-digest short-circuit so re-running infra-audit on an unchanged cloud does not churn §07's version despite the LLM narrative wording differing run to run |
| 2 | `_resolve_cloud_change_assignee` is generalized to `_resolve_org_persona_assignee(conn, org_id, persona)`; the `cloud_change` call site passes `persona="sre_ops"` explicitly — behavior unchanged | extend before create (A5/A7); ADR 0074 |
| 3 | `api_open_section_ratification` resolves `assigned_to` server-side via `_resolve_org_persona_assignee` when `body.persona == "sre_ops"` (today it only ever records the caller-supplied `persona`, `assigned_to` stays null) | ADR 0074 — the gap D1 left because nothing before D4 needed an assignee |
| 4 | `_require_section_ratification_approver(conn, approval, identity)` — a no-op unless `approval["persona"] == "sre_ops"`, in which case it mirrors `_require_cloud_change_approver` exactly (assignee or org admin, else `DossierGateForbidden`); wired into `approve_approval`/`reject_approval` next to the existing `SECTION_RATIFICATION_GATE` branch | ADR 0074 — 01/03/12/10/11's other ratifications are untouched |
| 5 | Opening a `section_ratification` gate on section **11** additionally reads `db.get_latest_audit_report(conn, kind="reliability", tenant_id=org_id)` and records `audit_report_id` in the gate's `patch_data`; the ratification detail response surfaces the attached report's `narrative` alongside the section text | ADR 0073 — attach, never merge; no change to §11's `text`/`version`/content-hash |
| 6 | `audit_reports` gains a nullable `repo_connection_id` column (additive migration); R6/R8/R10's `create_audit_report` call sites pass it when a repo connection is known; `get_latest_audit_report` gains an optional `repo_connection_id` filter, used only by D4's §11 attach lookup | closes a real correctness gap for multi-repo orgs (ADR 0073 § Consequences) — small and additive, in scope here because D4 is the first caller for which a wrong-repo digest is a real failure mode, not a hypothetical one |
| 7 | `map/04`, `map/05`, dated `docs/status/` + implementation-log entries | close the loop |

## Existing System Fit

- **`agent_monitoring/api.py::_approve_section_ratification`** (~1043) — unchanged. D4 adds a
  permission check *before* this function runs (item 4), not inside it; the ratify/stale-refuse logic
  D1 built is untouched.
- **`agent_monitoring/api.py::api_open_section_ratification`** (~2530) and
  **`db_sqlite.py::create_section_ratification_approval`** (~386) — extended: `assigned_to` resolution
  (item 3) and the §11 `audit_report_id` attach (item 5) both happen here, at open time, not at
  approve time.
- **`agent_monitoring/api.py::_resolve_cloud_change_assignee`** (~912) and
  **`_require_cloud_change_approver`** (~926) — the two functions item 2/4 generalize. Read them fully
  before renaming; the `cloud_change` call site must keep behaving identically.
- **`agent_monitoring/db_sqlite.py::get_latest_audit_report`** (~935) / `db_postgres.py` mirror —
  reused as-is for item 5/6; item 6 only adds an optional filter parameter, no signature-breaking
  change for `sre_digest.py`'s existing `kind="compliance"` call.
- **`agent_core/cli.py::cmd_infra_audit`** (~1318) — the `findings` dict (`{cloud, inventory, drift}`)
  already assembled before the LLM call is exactly the deterministic input item 1 hashes; do not hash
  `narrative` (non-deterministic per call) or include `context.metadata` (carries a repo-root path,
  environment-specific).
- **`agent_core/cli.py::cmd_report_baseline`** (~2781) and `derive_and_report_baseline_section`
  (~2902) — `report-baseline --text ... --input-digest ...` already accepts arbitrary `arc42_section`
  strings and an externally-computed digest; item 1 calls this exact CLI path, it does not extend
  `BaselineDeriver`.
- **`agent_core/baseline_deriver.py::BASELINE_SECTIONS`** — deliberately **not** touched. §07 reaches
  `baseline_sections` through `report-baseline` directly, the same mechanism `report-baseline`'s
  `--text`/`--text-file` flags already support for any section string; it does not need
  `assemble_input_document`'s five-section allowlist because it never calls `BaselineDeriver`.
- **`agent_monitoring/staleness.py::recompute_section_staleness`** — not modified. It is called from
  `api_ingest_baseline_section` on any version bump for any `arc42_section`; once §07 has a row, an
  infra-audit re-run that actually changes cloud state (different `input_digest` ⇒ version bump) is
  already enough to trigger it, with no D4-specific code.

## Functional Behavior (proposed)

```
§07 first sign-off:
  agent-cli infra-audit --cloud azure --report-baseline
    → findings = {cloud, inventory, drift}     (existing, unchanged)
    → input_digest = sha256(canonical_json(findings))     (NEW, mirrors baseline_deriver's own hash)
    → InfrastructureAgent narrates (existing, unchanged) → narrative
    → report-baseline --arc42-section 07 --text narrative
                       --produced-by track-c:infrastructure --input-digest input_digest
    → baseline_sections row "07" created, version=1, status=observed

  POST /api/baseline/sections/{07-id}/ratification  { persona: "sre_ops" }
    → assigned_to resolved from org_personas["sre_ops"] (or admin substitute)   (NEW)
    → approval opened, persona=sre_ops, assigned_to=<resolved>, target_version=1

  POST /api/approvals/{id}/approve   (caller = the resolved assignee, or an org admin)
    → _require_section_ratification_approver: persona=="sre_ops" → check assignee/admin   (NEW)
    → _approve_section_ratification: unchanged D1 path — ratifies §07 at v1

§11 sign-off, with attached evidence:
  POST /api/baseline/sections/{11-id}/ratification  { persona: "sre_ops" }
    → assigned_to resolved as above                                              (NEW)
    → latest audit_reports row kind="reliability", repo_connection_id=<this repo> → attached   (NEW)
    → patch_data: { baseline_section_id, arc42_section: "11", target_version, audit_report_id }
    → §11's own text/version/content_hash: untouched

  Signer views the gate: sees §11's text (Change Impact + Incident Learning, as always)
                          + the attached reliability narrative (context, not merged)
  → approves → ratifies §11's text at its own version, exactly as D1 built it

Later amendment — no new code needed:
  §07 or §11 re-derives, version bumps  →  D3's existing recompute_section_staleness fires
  (same as every other section) → the resolved sre_ops ratification is flagged stale, a fresh
  section_ratification gate opens, assigned_to carried over from the staled row.
```

## Data Changes

**`audit_reports`** — one additive, nullable column (item 6):

| Column | Type | Notes |
|---|---|---|
| `repo_connection_id` | text NULL | set by R6/R8/R10's `create_audit_report` call sites going forward; existing rows stay NULL (partial is a valid state — ADR 0034) |

**No other schema change.** `section_ratification`'s `patch_data` already accommodates
`audit_report_id` as a plain JSON key (item 5) — no `approvals` column added. `org_personas` (ADR
0063) is reused as-is.

## Contracts (proposed)

- **Ratification still ratifies exactly the section's own text and version.** Attaching evidence
  (item 5) never changes what "approve" means for the underlying `baseline_sections` row — ADR 0073.
- **The `sre_ops` approver check is persona-keyed, not section-keyed.** `_require_section_ratification_approver`
  reads `approval["persona"]`, never `approval`'s `arc42_section` — any current or future section
  ratified under `sre_ops` inherits the gate for free (ADR 0074).
- **§07's version only moves on a real change to what infra-audit found.** The `input_digest` gate
  (item 1) is the only thing standing between "the LLM phrased the same inventory differently" and a
  spurious version bump / stale flag — this is the same trap ADR 0048 §2 named for the five
  `BaselineDeriver` sections, applied here by hand since §07 bypasses that module.
- **Nothing here adds an enforcement branch tied to staleness.** ADR 0039 stands: a stale §07/§11
  blocks no release, no merge, no deploy. This spec adds an *access-control* check (who may resolve the
  gate), which is a different axis from staleness enforcement and does not touch it.

## Risks & Open Questions

- **`audit_reports.repo_connection_id` backfill is empty** — an org onboarded before this ships, with
  more than one connected repo, may see a wrong-repo digest attached to a §11 gate until a fresh
  `sre-digest` run populates the column for that repo. Acceptable (partial is a valid state); note it
  in the task's Evaluation Criteria as "new rows only."
- **`--report-baseline` is opt-in on `infra-audit`.** If a task makes it the default, every plain
  `agent-cli infra-audit` call (including ones with no `AGENT_PLATFORM_PAT` configured) starts posting
  to the baseline spool — out of scope, reject it; the flag stays explicit.
- **The LLM narration for §07 may fail without credentials** (`cmd_infra_audit` already degrades to
  inventory-only, `narrative=None`, when no LLM key is configured). `report-baseline --text` requires
  non-empty text — `--report-baseline` should no-op (skip the post, log a warning) rather than post an
  empty section when narration failed, not raise.
- **Admin-substitute approvals for `sre_ops` need no new UI** — `Approvals.tsx` already renders
  whatever `assigned_to`/gate type it is given generically (S2/S5); confirm during the task that a
  `section_ratification` row with `persona=sre_ops` doesn't need a new branch there, only that the
  existing gate-detail view can show the attached §11 narrative (item 5's second half).
- **Postgres** — no live PG locally; mirror the `db_sqlite.py` changes in `db_postgres.py`, stub-verify
  like every prior unit in this chain.

## Implementation Plan

One task file, [`tasks/01`](tasks/01-release-signoff.md):

| Step | What | Files |
|---|---|---|
| 1 | `audit_reports` additive migration (`repo_connection_id` nullable); thread it through R6/R8/R10's `create_audit_report` call sites; `get_latest_audit_report` gains an optional filter | `agent_monitoring/migrations/versions/00NN_*.py`, `db_sqlite.py`, `db_postgres.py`, `agent_core/cli.py` (3 call sites) |
| 2 | `--report-baseline` flag on `agent-cli infra-audit`: input-digest over `findings`, post via the existing `report-baseline` CLI path, no-op on empty narration | `agent_core/cli.py::cmd_infra_audit` |
| 3 | Generalize `_resolve_cloud_change_assignee` → `_resolve_org_persona_assignee(conn, org_id, persona)`; update the `cloud_change` call site | `agent_monitoring/api.py` |
| 4 | `api_open_section_ratification` resolves `assigned_to` via step 3's helper when `persona == "sre_ops"`; when `arc42_section == "11"`, attaches the latest `kind="reliability"` report id (repo-scoped, step 1) into `patch_data` | `agent_monitoring/api.py`, `db_sqlite.py::create_section_ratification_approval` (accept an optional extra patch_data key), `db_postgres.py` mirror |
| 5 | `_require_section_ratification_approver`; wire into `approve_approval` / `reject_approval` | `agent_monitoring/api.py` |
| 6 | Gate-detail read path (wherever the SPA/API surfaces one `section_ratification` approval) includes the attached report's `narrative` when present | `agent_monitoring/api.py`, `frontend/src/pages/Approvals.tsx` (read-only render, no new route) |
| 7 | Close the loop: `map/04` (`audit_reports` column, `patch_data` shape note), `map/05` (`--report-baseline` flag, the new assignee-resolution + approver-gate behavior), `docs/status/agent-context.md` + `phase-d-implementation-log.md`; flip this Status line | docs |

## Decisions Required Before Implementation

**None — decision-complete.** Resolved 2026-09-01 (user, this session; the four questions asked and
their answers are recorded as Verified Decisions below), plus two seam-shaped calls recorded as
[ADR 0073](../../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
and [ADR 0074](../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md).

## Verified Decisions

| # | Decision | By | Date |
|---|---|---|---|
| VD1 | **§07's baseline text is `agent-cli infra-audit`'s existing narrative, posted directly via `report-baseline` — no second LLM pass, no new `BaselineDeriver` prompt.** Adding `07` to `BASELINE_SECTIONS` and writing a new prompt pair was rejected: it would re-narrate the same read-only inventory a second time for no benefit, and the existing narrative is already arc42-§07-shaped (`## Summary / ## Inventory / ## Drift / ## Answer`). | User | 2026-09-01 |
| VD2 | **§07 must not churn on LLM phrasing.** Because the narrative is a fresh LLM call every `infra-audit` run, posting it as-is with no gate would version-bump §07 (and eventually stale a ratification) on wording differences alone even when the cloud didn't change. `--report-baseline` computes `input_digest` from the deterministic `findings` dict (never the narrative) and passes it to `report-baseline`, reusing `upsert_baseline_section`'s existing digest-match no-op — the same trap ADR 0048 §2 solved for the five `BaselineDeriver` sections, applied by hand here since §07 bypasses that module. | User (grounded in `baseline_deriver.py` / `upsert_baseline_section` read during this session) | 2026-09-01 |
| VD3 | **§11's reliability digest attaches to the ratification gate; it is never merged into §11's derived text.** Recorded as [ADR 0073](../../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md) (seam-shaped, K1). | User | 2026-09-01 |
| VD4 | **A release sign-off is two independent `section_ratification` gates (07 and 11), never one joint "release approved" object.** No new approval type, no aggregation logic. This restates ADR 0047's "ratifying the baseline as a whole is not a thing" for the release case specifically — a joint gate was rejected as reintroducing exactly the whole-baseline aggregate ADR 0047 already ruled out, for a different reason (release readiness, if ever surfaced as one screen, reads both section statuses — a UI concern, not a data-model one). | User | 2026-09-01 |
| VD5 | **The `sre_ops` sign-off is approver-gated, not self-service like the other four `section_ratification` personas.** Recorded as [ADR 0074](../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md) (seam-shaped, K1). | User | 2026-09-01 |
| VD6 | **`audit_reports` gains `repo_connection_id` (nullable, additive) in this unit, not deferred.** `get_latest_audit_report` is tenant-scoped only today; for a multi-repo org this makes D4's §11 attach non-deterministic about which repo's digest it shows. Deferring it was considered and rejected: D4 is the first caller for which the gap is a real, demonstrable wrong-answer, not a hypothetical one, and the fix is a one-column additive migration plus threading an already-available value through three existing call sites — small enough to close now rather than open a second unit to close it later. | User (raised as a gap found while reading `db_sqlite.py::get_latest_audit_report` during this session) | 2026-09-01 |
| VD7 | **`--report-baseline` on `agent-cli infra-audit` is opt-in, not the default.** Matches `agent-cli report-run`'s sibling pattern (ADR 0044) of explicit, separate reporting rather than folding a new side effect into an existing command's default behavior; also avoids every plain `infra-audit` call (including CI/local ones with no `AGENT_PLATFORM_PAT`) silently starting to spool baseline records. | User | 2026-09-01 |

## Constitutional Alignment

| Rule | How this spec complies |
|---|---|
| **Extend before create (A5/A7)** | Reuses `section_ratification`, `org_personas`, `_resolve_cloud_change_assignee` (renamed, not duplicated), `get_latest_audit_report`, `report-baseline`'s existing `--text`/`--input-digest` flags. No new approval type, no new baseline-object mechanism. |
| **Seam / ADR discipline (K1)** | Two seams identified and closed with ADRs 0073/0074 before any task was written, per the escalation protocol. |
| **Deterministic vs LLM (ADR 0006 / ADR 0035 amendment)** | The permission check, the digest gate, and the attach lookup are all deterministic reads/comparisons — no model in any of item 2–6. |
| **Hosted app never executes (ADR 0015)** | §07's narration runs in the execution runtime (`agent-cli infra-audit`), same as every other BaselineDeriver-adjacent path; the hosted side only ingests. |
| **Surfaced, not enforced (ADR 0039)** | No new code path blocks anything on a stale or unratified §07/§11 — this spec only adds who may *resolve* a gate, not what a stale/unresolved gate prevents. |
| **Map updated with the wiring** | Step 7 updates `map/04` (`audit_reports` column) and `map/05` (`--report-baseline`, the assignee/approver-gate behavior). |

## Success Criteria

- [ ] `uv run alembic upgrade head` adds `audit_reports.repo_connection_id`; `downgrade -1` drops it cleanly (SQLite live; Postgres dialect-neutral).
- [ ] `agent-cli infra-audit --cloud azure --report-baseline` (with credentials + a repo connection configured) creates a `baseline_sections` row for `arc42_section="07"`, `status="observed"`, `version=1`.
- [ ] Running it again with an unchanged live inventory does **not** bump §07's version (input-digest no-op), even though the narrative text differs across the two LLM calls.
- [ ] Running it with a changed inventory bumps §07's version to 2.
- [ ] `POST /api/baseline/sections/{07-id}/ratification {persona: "sre_ops"}` opens a gate with `assigned_to` populated from `org_personas["sre_ops"]` when set, else the org's earliest admin (substitute).
- [ ] `POST /api/approvals/{id}/approve` for that gate: succeeds when called by the resolved assignee or an org admin; returns `403` (`DossierGateForbidden`) for any other org member.
- [ ] The same open/approve/reject behavior holds for a `section_ratification` gate on section 01 (or any non-`sre_ops` persona) **unchanged** — self-service, no `403` for an unrelated member.
- [ ] Opening a ratification on section 11 attaches the latest `audit_reports(kind="reliability")` row for that repo connection into `patch_data["audit_report_id"]`; approving it does not change section 11's `text`, `content_hash`, or `version`.
- [ ] With two repo connections in one org, each with its own `kind="reliability"` report, opening a §11 ratification for repo A attaches repo A's report, not repo B's.
- [ ] A later amendment to §07 or §11 (any version bump) stales the resolved `sre_ops` ratification and opens a fresh gate — via D3's **existing, unmodified** `recompute_section_staleness`, with no new code path.
- [ ] `uv run pytest` → baseline + new tests, no regressions. Real number in the log.
- [ ] `map/04`, `map/05` updated; implementation-log + agent-context entries dated.

## Review Notes

- **§07 must never gain a `BaselineDeriver` prompt.** If a task adds `"07"` to `BASELINE_SECTIONS` or
  writes `agent_core/prompts/baseline/07/`, that is VD1 reversed — reject it.
- **The input-digest must be computed from `findings`, never from `narrative`.** If a task hashes the
  LLM narrative text (or omits the digest entirely), §07 will churn every re-run — VD2 violated,
  reject it.
- **The approver gate must be persona-keyed.** If a task branches on `arc42_section in ("07","11")`
  instead of `approval["persona"] == "sre_ops"`, it will silently fail to gate a future `sre_ops`
  section and will incorrectly gate a future non-`sre_ops` use of 07/11 — ADR 0074 violated, reject it.
- **§11's `text`/`version`/`content_hash` must not change because of the attach.** If a task's §11
  attach path calls `upsert_baseline_section` or otherwise touches the section row, that is ADR 0073
  reversed — reject it. The attach is a `patch_data` write on the *approval*, nothing else.
- **No joint release object.** If a task introduces an `approvals.type` other than the existing
  `section_ratification`, or any table/column that spans both 07 and 11 as one row, that is VD4
  rejected — reject it.
- **Other `section_ratification` personas must remain self-service.** The `403` test for `sre_ops`
  and the *absence* of a `403` for section 01 are both required criteria — a task that only tests the
  gated path has not proven the narrowing.
- **Nothing here enforces staleness.** If a task adds a check that blocks an action because §07/§11 is
  stale, that is ADR 0039 reversed — reject it; this spec only changes who may resolve a gate.
