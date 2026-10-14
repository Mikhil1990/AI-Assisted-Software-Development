# Spec Plan: the stage path is suggested at intake and confirmed at Triage, alongside the kind

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U33** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S3** — [contract.md](../../../requests/04-dossier-states-and-question-order/contract.md#steps--each-its-own-review-mode-a-and-its-own-build).
**Governing ADR:** [0217](../../../../decisions/0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md)
§1, §2, §4 (reviewed and closed for this spec 2026-09-27 — see the ADR's own Review section).
§3 (Analysis/Design as separate planning runs) stays **Proposed** — it is **S4**'s review, not this
one's; S4 depends on S2 alone, and this spec does not touch `plan_build._run_feature_planning`.
**Builds on:** [phase-b/74](../74-stage-table-and-sequence-engine/spec-plan.md) (`REQUEST_STAGES` —
this spec suggests and confirms a subset/order of its existing seven keys, it adds no new stage) and
the existing five-way fail-open pattern on `ProductUnderstandingAgent.compute_required_personas`
(`required_personas`/`brief`/`terms`/`constraints`/`ux_intent`, units D10/U15/U24/U25) and on
`_approve_level_1_decision`'s `ratified_personas`/`ratified_repos`/`work_kind` parameters (D10, ADR
0177 §1, ADR 0104 §5), both of which this spec extends rather than replaces.
**Status:** `built` · 2026-09-27 · unit U33 · one session, `tasks/01` → `tasks/02`, no
migration.

---

## Start here

- **What this delivers, in one sentence:** the same LLM call that already proposes the required
  persona set (at open-dossier) gains two more independently-parsed, independently-fail-open
  fields — `stage_path` (which of `REQUEST_STAGES`'s seven keys this request needs, in their fixed
  order) and `kind_suggestion` (the model's own kind judgment, only when it disagrees with the
  requester's) — and the existing Triage-gate approve call (`level_1_decision`) gains a
  `ratified_stages` parameter, filtered through the computed set and re-sorted to `REQUEST_STAGES`'s
  own order, exactly like `ratified_repos` already filters through `computed_repos`. Nothing here
  changes what gate opens when, what a stage's must-exist check reads, or which planning run fires —
  those are S4's and S5's jobs. This spec only computes, stores and lets the PM confirm the path.
- **The session unit is the whole spec — two task files, one session** (no migration, so the
  two-condition grouping rule in CLAUDE.md §2 does not bind a split).
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
  first edit and report the real count; do not trust a number in this file.
- **What is genuinely true today, verified 2026-09-27 against source:**
  - `ProductUnderstandingAgent.compute_required_personas` (`agent_core/agents/product_understanding.py:481-725`)
    already returns five independently-parsed halves from one JSON reply
    (`required_personas`, `brief`, `terms`, `constraints`, `ux_intent`), each validated or dropped on
    its own and each carrying its own `*_error` field. `_compute_and_store_required_personas`
    (`agent_core/cli/dossier.py:288-481`) stores each with `merge_dossier_meta`, independently,
    inside `cmd_open_dossier`'s fail-open block.
  - `_approve_level_1_decision` (`agent_monitoring/api/_helpers.py:4789-5015`) already accepts
    `ratified_repos` (filtered through `dispatch.get("repos", [])`, the computed set — "trim or
    restore, never invent", ADR 0177 §1) and `work_kind` (a direct correction, recorded in a
    `history` list on dossier meta, `_record_work_kind_correction`, `_helpers.py:2032-2049`) on the
    same `level_1_decision` approval `ApproveRequest` already carries (`_helpers.py:286-308`).
  - `REQUEST_STAGES` (`_helpers.py:1437-1488`, phase-b/74) is the closed seven-key vocabulary
    (`intake`, `triage`, `analysis`, `design`, `implementation`, `verification`,
    `release_readiness`) this spec suggests a subset/order of. Nothing reads that subset yet —
    `request_stages_view`/`request_sequence` still walk all seven unconditionally; that is
    unchanged by this spec (S4/S5's job to consume `stage_path.ratified`, not named in either
    step's own acceptance criteria yet — a gap to report, not to fill here).
  - `DossierOpenRequest.work_kind` (`_helpers.py:234-251`) is validated against `WORK_KINDS` at the
    route (`api_open_dossier`), not by a pydantic validator — this spec's `suggested_kind` reuses
    that same vocabulary, not a new one.

## Verified Decisions

Implementation-shape only — ADR 0217 §1, §2, §4 already closed the product-shape questions (see the
ADR's Review section). These are this spec's own calls, editable in place with a dated note if a
later step needs to revise one.

- **VD1 — `stage_path` is a sixth side-channel on the existing call, not a new agent or a second LLM
  call.** Extend `_REQUIRED_PERSONAS_SYSTEM_PROMPT`/`_REQUIRED_PERSONAS_USER_TEMPLATE` (or the
  system prompt only, if the user template needs no new input) to also ask for
  `stage_path: [<stage keys>]`, and extend `compute_required_personas`'s return dict with
  `stage_path: List[str]` + `stage_path_error: Optional[str]`, parsed with the same discipline as
  `terms`/`constraints`: a non-list or unparseable value sets the error and leaves the list empty at
  the *method* level. Each returned key is checked against `REQUEST_STAGES`'s vocabulary and dropped
  (logged) if outside it — the same drop-and-log discipline `required_personas` already applies to
  `REQUIRED_PERSONA_VOCABULARY`.
- **VD2 — the *stored* default on failure is the full path, not an empty one — this is where
  `stage_path` genuinely differs from every other side-channel on this call.** `terms`/`constraints`/
  `ux_intent`/an empty `required_personas` are all *legal* empty answers (ADR 0217's Review: an empty
  persona set opens zero gates). An empty stage path is not safe the same way — it would make every
  stage's gate look unreachable. `_compute_and_store_required_personas` (the storage layer, not the
  agent method) is where this is enforced: if `stage_path_error` is set, or the returned list is
  empty, or it fails the vocabulary check entirely, the **stored** `stage_path.proposed` is
  `list(REQUEST_STAGES)` (ADR 0217 §1's own "fail-open to the full path" text, made literal) — never
  the empty list the agent method itself may have returned on a parse failure.
- **VD3 — `kind_suggestion` is a seventh side-channel, only present when it disagrees with the
  requester's kind.** Extend the same prompt/parse with `suggested_kind: Optional[str]` +
  `suggested_kind_reason: Optional[str]` (validated against `WORK_KINDS`, dropped to `None` if
  outside it or equal to the `work_kind` seed already given to the prompt — no value asserting "I
  agree" is worth storing). Stored as `kind_suggestion: {"suggested": ..., "reason": ...,
  "error": ...}` via `merge_dossier_meta`, independent of every other field on this call — a failure
  here never touches `stage_path`, `required_personas`, or any of the other four.
- **VD4 — `stage_path.proposed` and `kind_suggestion` are computed independently and may disagree.**
  The model is not asked to reconcile its own kind judgment with its own stage-path pick before
  returning either — the same "independent halves, independently fail open" discipline
  `terms`/`constraints`/`ux_intent` already use, chosen over teaching the prompt to cross-check
  itself (harder to debug when one half is wrong, and no evidence anything needs it yet).
- **VD5 — `ratified_stages` on `ApproveRequest` follows `ratified_repos`'s exact filter shape, with
  one addition `ratified_repos` does not need: re-sorting to `REQUEST_STAGES`'s own key order.**
  `_approve_level_1_decision` gains a `ratified_stages: Optional[list] = None` parameter. `None`
  leaves the computed `stage_path.proposed` standing (mirrors `ratified_repos=None`). A list is
  filtered to `{s for s in ratified_stages if s in computed_stages}` (never inventing a stage outside
  what was proposed — same non-negotiable `ratified_repos` already enforces) and then **re-ordered to
  `REQUEST_STAGES`'s own key order**, discarding whatever order the request body happened to list
  them in — ADR 0217 §2's "never reorders them," made literal. Recorded on the approval's
  `patch_data` as `ratified_stages`/`computed_stages` (same two-key shape `ratified_repos`/
  `computed_repos` already use) and merged into dossier meta as `stage_path.ratified` /
  `.ratified_at` / `.ratified_by` (same three-key shape the ratified persona set already uses).
  *Note 2026-10-15 ([ADR 0269](../../../../decisions/0269-the-triage-approver-may-add-a-stage-the-ai-dropped-not-only-remove-one.md) amends ADR 0217 §2):* the "never inventing a stage outside what
  was proposed" filter is lifted — any `REQUEST_STAGES` key is kept, other keys are ignored, and
  Intake/Triage/Release readiness are always added. The re-sort and the storage shape are unchanged.
- **VD6 — the three kept kinds need no new storage, only a shared read.** *Requested* is
  `dossiers.work_kind` as set at creation (already stored, D15). *Approved* is today's
  `dossiers.work_kind` after any level-1 correction (already stored via
  `_record_work_kind_correction`'s `history`, unchanged by this spec). *Suggested* is this spec's new
  `kind_suggestion.suggested` (VD3). All three already live on the dossier once VD3 lands — this spec
  adds no combined "kind" object; a future Triage-handover render (S7's job, same precedent as S1's
  `passed` field and S2's computed-view handover) reads all three from where they already are.
- **VD7 — no migration.** Every write in this spec goes through `merge_dossier_meta` (dossier meta,
  already a JSON column) and the approval's existing `patch_data` column — the exact precedent
  `required_personas`/`ratified_repos`/`work_kind` already set.
- **VD8 — out of scope, explicitly.** Nothing in this spec makes `request_stages_view`,
  `request_sequence`, or any planning run read `stage_path.ratified` to skip a stage's gate or its
  planning run. That consumption is not named in S4's or S5's own acceptance criteria either — this
  spec surfaces the gap (Review Notes below) rather than quietly filling it or quietly assuming
  another step already owns it.

## Steps

1. **`tasks/01`** — extend `_REQUIRED_PERSONAS_SYSTEM_PROMPT`/`_REQUIRED_PERSONAS_USER_TEMPLATE` and
   `compute_required_personas` (VD1, VD3, VD4) with `stage_path`/`stage_path_error` and
   `suggested_kind`/`suggested_kind_reason`/`kind_suggestion_error`; extend
   `_compute_and_store_required_personas` to store both via `merge_dossier_meta`, with VD2's
   full-path fail-open default enforced at the storage layer, not the agent method.
2. **`tasks/02`** — add `ratified_stages` to `ApproveRequest` and thread it into
   `_approve_level_1_decision` (VD5), filtered and re-ordered against `stage_path.proposed` the same
   way `ratified_repos` is filtered against `computed_repos`; store `stage_path.ratified`/
   `.ratified_at`/`.ratified_by` on dossier meta.

## Review Notes

A naive read of "AI suggests, PM confirms" can pass while missing the real regressions:

- **Do not let a parse failure store an empty `stage_path.proposed`.** VD2 is the one place this
  spec's fail-open behavior differs from every sibling field on the same call — verify the failure
  path explicitly (stub an unparseable model reply and confirm the stored list is all seven keys,
  not empty and not absent).
- **Do not let `ratified_stages` accept the caller's order.** A request body listing
  `["design", "intake"]` must store `["intake", "design"]` (or whichever of the two comes first in
  `REQUEST_STAGES`), never the literal input order — this is the one place `ratified_stages` is *not*
  a copy of `ratified_repos`'s shape.
- **Do not wire anything to skip a stage's gate or a planning run from `stage_path.ratified`.** That
  is S4's/S5's job, not named in either step's own acceptance criteria yet — leave the gap named in
  this spec's own close-out rather than silently deciding it here.
- **`suggested_kind` must never fire when it agrees with the requester's kind.** A suggestion that
  just restates the input is noise on the Triage handover, not a real second opinion — the parse
  step (VD3) drops a suggestion equal to the seed `work_kind`.

## Evaluation Criteria

1. A dossier opened with `work_kind="bug"` and a real or stubbed model reply naming a path without
   `"design"` stores exactly that list, in `REQUEST_STAGES`'s own key order, as
   `stage_path.proposed` on the dossier's meta — local script/`TestClient` check, before/after.
2. A stubbed unparseable/empty model reply for the same call results in `stage_path.proposed`
   holding all seven `REQUEST_STAGES` keys and `stage_path.suggestion_error` naming why (VD2) —
   never an empty or absent list.
3. Approving the dossier's `level_1_decision` gate with
   `ratified_stages=["intake","triage","analysis","implementation","verification","release_readiness"]`
   stores that exact list (dropping `"design"`) as `stage_path.ratified`, distinct from
   `stage_path.proposed`; omitting `ratified_stages` on the approve call leaves `stage_path.ratified`
   unset and `.proposed` standing (mirrors `ratified_repos=None`).
4. Approving with `ratified_stages` given out of order (e.g. `["design","intake"]`, both present in
   `.proposed`) stores them back in `REQUEST_STAGES`'s own order, not the input order (VD5's
   re-sort) — a value outside `.proposed` in the list is silently dropped, never inserted.
5. A stubbed model reply naming `suggested_kind` equal to the request's own `work_kind` results in no
   `kind_suggestion.suggested` being stored (VD3's dedup); a reply naming a different, valid kind
   stores it with its reason, independent of whether `stage_path` on the same reply parsed
   successfully or not (VD4).
6. `uv run pytest` passes at the recorded baseline count; any pre-existing failure is named, not
   silently absorbed.
