# Task 02 — the PM confirms (or edits) the stage path at the same Triage gate that confirms kind, people and repos

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** U33 · **Request:** 04, step S3

## ⚠️ Before you start

- Read the spec plan's **Start here**, **Verified Decisions VD5–VD8**, and **Review Notes** in full.
- Read `_approve_level_1_decision` end to end (`agent_monitoring/api/_helpers.py:4789-5015`),
  especially the `ratified_repos` block (`computed_repos`/`effective_repos`, the `patch_data`
  write) — this task adds a fourth parameter of the same shape, with one addition (VD5's re-sort).
  Read `ApproveRequest` (`_helpers.py:286-308`) for the existing docstring convention to extend.
- Confirm `tasks/01` is done (this task reads `stage_path.proposed`, which `tasks/01` writes) and
  that this task's own test baseline is `tasks/01`'s recorded post-change count.

## Steps

1. Add `ratified_stages: Optional[List[str]] = None` to `ApproveRequest`
   (`agent_monitoring/api/_helpers.py`), documented the same way `ratified_repos`/`work_kind` already
   are — what it means, that it is only meaningful on a `level_1_decision` gate, and that omitting it
   leaves the computed set standing.
2. In `_approve_level_1_decision`, add a `ratified_stages: Optional[list] = None` parameter (mirror
   `ratified_repos`'s signature position). Read `computed_stages` from the dossier's
   `stage_path.proposed` (fetched the same way `dossier_required_personas`/`dispatch` already are —
   via the dossier's merged meta, not a fresh LLM call). If `ratified_stages is None`,
   `effective_stages = computed_stages` (the proposed set stands, unchanged). Otherwise:
   - filter to `{s for s in ratified_stages if s in computed_stages}` (never invent a stage outside
     what was proposed — same non-negotiable `ratified_repos` already enforces);
   - **re-sort the filtered set to `REQUEST_STAGES`'s own key order** (`[k for k in REQUEST_STAGES if
     k in filtered]`) — VD5's one departure from a literal copy of `ratified_repos`, which has no
     order to preserve.
3. Record `patch["ratified_stages"]`/`patch["computed_stages"]` on the approval's `patch_data`,
   mirroring exactly how `ratified_repos`/`computed_repos` are already recorded a few lines above in
   the same function.
4. After the approval resolves, merge `stage_path.ratified` = `effective_stages`,
   `stage_path.ratified_at` = now, `stage_path.ratified_by` = `resolved_by` into dossier meta via
   `merge_dossier_meta` — the same three-key shape `required_personas.ratified`/`.ratified_at`/
   `.ratified_by` already uses a few lines below in the same function.
5. Route wiring: confirm (or add, if missing) the call site that passes a request body's
   `ratified_stages` through to `_approve_level_1_decision` — check wherever `ratified_repos` is
   threaded from `approve_approval`/the API route today and add `ratified_stages` alongside it.

## Evaluation Criteria

1. Approving a dossier's `level_1_decision` gate with
   `ratified_stages=["intake","triage","analysis","implementation","verification","release_readiness"]`
   (dropping `"design"`, itself present in `stage_path.proposed`) stores that exact list as
   `stage_path.ratified` — distinct from `stage_path.proposed`, which is unchanged.
2. Omitting `ratified_stages` on the approve call leaves `stage_path.ratified` unset and
   `stage_path.proposed` standing — mirrors `ratified_repos=None`'s behavior exactly.
3. Passing `ratified_stages` out of order (e.g. `["design","intake"]`, both present in
   `.proposed`) stores them back in `REQUEST_STAGES`'s own order (`["intake","design"]`), never the
   input order (VD5).
4. Passing a stage name not present in `stage_path.proposed` is silently dropped, never stored and
   never raises — same discipline `ratified_repos` already applies to a name outside
   `computed_repos`.
5. `ratified_personas`, `ratified_repos`, and `work_kind` on the same approve call behave exactly as
   before this task (no regression to the three existing parameters from adding a fourth).
6. `uv run pytest` passes at the recorded baseline count; name any pre-existing failure rather than
   absorbing it.
