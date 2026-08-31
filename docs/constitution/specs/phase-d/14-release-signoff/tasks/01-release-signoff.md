# Task 01: §07 baseline path, assignee resolution, approver gate, §11 evidence attach

**Spec:** [Release Sign-off](../spec-plan.md) — the whole Implementation Plan (steps 1–7).
**Governing:** [ADR 0073](../../../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md),
[ADR 0074](../../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md),
[ADR 0063](../../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)
(read in full — this task generalizes two of its functions), [ADR 0047 §5](../../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md).
**Depends on:** unit D1 (`phase-d/10`, built) and unit D3 (`phase-d/12`, built) — both are read-only
dependencies here; **this task must not modify `_approve_section_ratification`'s ratify logic or
`agent_monitoring/staleness.py` at all.** If a step seems to need either, stop — you've drifted out of
scope.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → the number this task's implementation-log entry must
compare against. `uv run alembic heads` → your migration (step 1) chains off the current head.

**2. Read the four functions you are about to touch, in full, before editing any of them:**
`agent_monitoring/api.py::_resolve_cloud_change_assignee` (~912), `_require_cloud_change_approver`
(~926), `api_open_section_ratification` (~2530), `create_section_ratification_approval` in
`db_sqlite.py` (~386) and its `db_postgres.py` mirror. Every step below is a small, additive change to
one of these five places — know the current behavior before touching it.

**3. There are no forks — VD1–VD7 in the spec plan are closed:**
- §07's text is `infra-audit`'s **existing** narrative, posted via `report-baseline`, **no** new
  `BaselineDeriver` prompt, **no** second LLM call (VD1).
- The `input_digest` posted with it is computed from `findings` (`{cloud, inventory, drift}`), **never**
  from `narrative` (VD2) — this is the whole point of step 2; get it backwards and §07 churns every run.
- §11's reliability digest **attaches** to the ratification gate's `patch_data`; it **never** touches
  §11's `text`/`content_hash`/`version` (VD3 / ADR 0073).
- A release sign-off is **two independent** `section_ratification` gates — no joint object, no new
  `approvals.type` (VD4).
- Only the `sre_ops` persona gets the approver gate; every other `section_ratification` persona
  (01/03/12/10, and 11 itself when *not* signed by `sre_ops`) stays exactly as self-service as D1
  built it (VD5 / ADR 0074) — **branch on `approval["persona"]`, never on `arc42_section`.**
- `audit_reports.repo_connection_id` is added **now**, nullable, additive — not deferred (VD6).
- `--report-baseline` on `infra-audit` is **opt-in** — a new flag, not a change to the command's
  default behavior (VD7).

**4. Traps:**
- **Don't gate `_approve_section_ratification` itself.** The new check
  (`_require_section_ratification_approver`) is called from `approve_approval`/`reject_approval`
  *before* dispatching to `_approve_section_ratification` / the reject path — mirror exactly where
  `_require_cloud_change_approver` is called relative to `_approve_cloud_change_gate`. Do not add an
  identity parameter to `_approve_section_ratification`'s own signature.
- **The permission check is a no-op for every persona except `sre_ops`.** Write the early-return first
  and test it: section 01's self-service `approve` must still succeed from any org member with no
  `403`, unchanged from today.
- **`_resolve_org_persona_assignee` must be a straight generalization**, not a rewrite. Diff the old
  `_resolve_cloud_change_assignee` against the new function body — the only change should be
  `"sre_ops"` becoming a parameter. The `cloud_change` call site passes `persona="sre_ops"` explicitly
  and its behavior (including the `is_substitute` return value) must be bit-for-bit identical to today.
- **The §07 input digest is computed exactly like `baseline_deriver.compute_input_digest`, by hand** —
  `sha256("sha256:" + canonical form of findings)`. Reuse `baseline_deriver.canonical_json`/the
  `_clean` volatile-key stripping if it's convenient to import; do not hand-roll a second, slightly
  different canonicalization.
- **`report-baseline`'s existing fail-open spool applies unchanged** — step 2's `--report-baseline`
  path is just another caller of the same CLI command; don't add a second spool or a second
  credentials check.
- **`get_latest_audit_report`'s new `repo_connection_id` filter is additive** — the existing
  `kind="compliance"` call in `sre_digest.py` must keep working with no argument change (it stays
  tenant-only; only D4's `kind="reliability"` §11 lookup passes the new filter).
- **Empty narration must no-op, not post an empty section.** `cmd_infra_audit` already sets
  `narrative = None` when there's no LLM key or the call failed — `--report-baseline` must skip the
  post (log a warning) in that case, never call `report-baseline --text ""`.
- **Both backends mirrored** (ADR 0007) — every `db_sqlite.py` change in steps 1/3/4 gets a
  `db_postgres.py` mirror, even though only SQLite runs in the suite.
- **No enforcement branch anywhere.** Grep your own diff for `stale` — there should be zero new hits;
  this task does not touch staleness at all.

## Steps

| Step | What | Files | Evaluation |
|---|---|---|---|
| 1 | `audit_reports` gains nullable `repo_connection_id` (additive migration, next free revision). Thread it through the three `create_audit_report` call sites in `agent_core/cli.py` (`cmd_infra_audit`, the pipeline-audit call, `cmd_sre_digest`) — each already knows its repo connection id via the existing tenant/repo resolution, pass it through. `get_latest_audit_report` gains an optional `repo_connection_id` keyword filter (default `None` = today's tenant-only behavior). | `agent_monitoring/migrations/versions/00NN_*.py`, `db_sqlite.py`, `db_postgres.py`, `agent_core/cli.py` | `alembic upgrade head` / `downgrade -1` clean both directions; existing `sre_digest.py` `kind="compliance"` call unmodified and still passes its existing test |
| 2 | `--report-baseline` flag on `agent-cli infra-audit`. Compute `input_digest` from `findings` (the dict already built before the LLM call), skip the post if `narrative` is falsy, else call the existing `report-baseline`/`_post_or_spool_baseline` path with `arc42_section="07"`, `produced_by="track-c:infrastructure"`, the computed digest. | `agent_core/cli.py::cmd_infra_audit` | Two consecutive `infra-audit --report-baseline` runs against an unchanged inventory produce one `baseline_sections` row at `version=1` (no bump on the second call, even though narrative text differs); a changed inventory bumps to `version=2` |
| 3 | Generalize `_resolve_cloud_change_assignee` → `_resolve_org_persona_assignee(conn, org_id, persona)`; update its one call site to pass `persona="sre_ops"`. | `agent_monitoring/api.py` | Existing `cloud_change` assignee-resolution tests pass unmodified |
| 4 | `api_open_section_ratification`: when `body.persona == "sre_ops"`, resolve `assigned_to` via step 3's function and pass it to `create_section_ratification_approval`. When `section["arc42_section"] == "11"`, look up `db.get_latest_audit_report(conn, kind="reliability", tenant_id=org_id, repo_connection_id=<this section's repo connection>)` and pass its id through to `create_section_ratification_approval` as an extra `patch_data` key (`audit_report_id`), only when a report exists. | `agent_monitoring/api.py`, `db_sqlite.py::create_section_ratification_approval` (accept an optional `extra_patch_data: dict \| None`), `db_postgres.py` mirror | Opening a ratification on a non-`sre_ops` persona, or on a section other than 11, produces `patch_data` identical to today's shape (no `assigned_to`, no `audit_report_id`) |
| 5 | `_require_section_ratification_approver(conn, approval, identity)`: no-op unless `approval["persona"] == "sre_ops"`; then mirror `_require_cloud_change_approver`'s assignee-or-admin check. Call it from `approve_approval` and `reject_approval`, in the `SECTION_RATIFICATION_GATE` branch, before dispatching. | `agent_monitoring/api.py` | `sre_ops`-persona gate: assignee or admin succeeds, any other member gets `403`; section-01-persona gate: any org member still succeeds, no `403` |
| 6 | Wherever one `section_ratification` approval's detail is read (API response and/or `Approvals.tsx`), include the attached report's `narrative` when `patch_data.audit_report_id` is present — a read-only addition, no new route. | `agent_monitoring/api.py`, `frontend/src/pages/Approvals.tsx` | `tsc --noEmit` clean; a gate opened on section 11 with a reliability report present returns the narrative in its detail read; a gate with none returns the same shape it does today |
| 7 | Close the loop: `map/04` (`audit_reports.repo_connection_id`, the `patch_data.audit_report_id` shape note), `map/05` (`--report-baseline` flag, the assignee-resolution + approver-gate behavior on `section_ratification`), dated entries in `docs/status/agent-context.md` and `docs/status/phase-d-implementation-log.md`, flip this spec's Status line to `built`. | docs | Both doc files carry a dated entry naming this session; `spec_status_rollup.py --check` passes |

## Evaluation Criteria

Restated from the spec's Success Criteria — verify each with a real command and its output, not by
inspection:

- [ ] `uv run alembic upgrade head` / `downgrade -1` clean, both directions.
- [ ] `agent-cli infra-audit --cloud azure --report-baseline` creates `baseline_sections("07")` at `version=1`; a second identical run does not bump it; a changed-inventory run bumps to `version=2`.
- [ ] `POST /api/baseline/sections/{07-id}/ratification {persona: "sre_ops"}` → `assigned_to` = the org's `org_personas["sre_ops"]` holder, or the earliest admin when unset.
- [ ] Approve as the resolved assignee or an admin → `200`. Approve as an unrelated member → `403` / `DossierGateForbidden`.
- [ ] The identical open/approve sequence on section 01 (or any non-`sre_ops` persona) succeeds for any org member — unchanged, no `403`.
- [ ] Opening a ratification on section 11 attaches the latest repo-scoped `kind="reliability"` report id into `patch_data`; approving it leaves section 11's `text`/`content_hash`/`version` unchanged.
- [ ] Two repo connections in one org, each with its own reliability report → opening a §11 gate for repo A attaches repo A's report only.
- [ ] A version-bumping amendment to §07 or §11 stales the resolved `sre_ops` ratification and opens a fresh gate — via **D3's unmodified** `recompute_section_staleness`; no new staleness code exists in this diff.
- [ ] `uv run pytest` — record the before/after count in the implementation log.
- [ ] `map/04`, `map/05`, `docs/status/agent-context.md`, `docs/status/phase-d-implementation-log.md` all carry this session's changes; spec Status line flipped.
