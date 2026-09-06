# Task 03 — The kind seeds the computation, and level-1 widens

**Spec:** [The work request and its kind](../spec-plan.md) · unit **D15** · session **B2** (alone)
**Migration:** none. If you reach for `alembic revision` in this task, stop and report it — the spec's
one migration was `tasks/02`'s `0047`.

## ⚠️ Before you start

- **`tasks/01` and `tasks/02` must both be built and verified**, with `0047` applied against a real
  database. This task consumes the roster and the three columns; it creates neither.
- Read [ADR 0104](../../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §2, §3, §4, §5; [ADR 0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  §1/§3/§4 **in full** — this task edits the pass that ADR governs;
  [ADR 0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §7; and the spec's **VD3–VD8, VD10** and **Review Notes 1, 2, 3, 5**.
- **Settle first — this task changes an LLM prompt and an authorization rule in one sitting.** They are
  the two highest-risk edits in the spec. Do them as two separate checkpoints, verifying the first in
  full before starting the second. Steps 1–3 are the prompt; steps 4–6 are the gate.
- **Read these before touching the prompt:**
  `agent_core/agents/product_understanding.py` — `_REQUIRED_PERSONAS_SYSTEM_PROMPT` (line ~39),
  `_REQUIRED_PERSONAS_USER_TEMPLATE` (line ~73), `compute_required_personas` (line ~339) and the
  vocabulary drop at line ~407. Note that the pass **already** takes a `feature_description` and the
  org's documents — this task adds two named inputs, it does not add the concept of an input.
- **Read these before touching the gate:**
  `agent_monitoring/api/_helpers.py` — `LEVEL_1_DECISION_PERSONA` (line ~1032),
  `_require_assigned_or_substitute` (line ~1225), `_approve_level_1_decision`, and the existing
  self-raise refusal on urgency in `_app.py` (`403 "Urgency is raised by another stakeholder, not the
  item's assignee"`) — that 403 is the precedent for step 6, reuse its shape.

## Steps

### Checkpoint A — the kind reaches the computation

1. **`compute_required_personas` gains two named inputs**: `work_kind` and `request_text`. Both
   optional, because a pre-D15 dossier has neither and must keep working.
2. **They go into `_REQUIRED_PERSONAS_USER_TEMPLATE` as their own labelled sections**, alongside the
   existing feature description, product profile, mirrored docs and repo profile. A kind of `other`, or
   a missing kind, renders the section as explicitly absent — never as an invented default (VD4).
3. **The system prompt learns what a kind *is*, not what each kind *implies*** (VD3, Review Note 1).
   Tell it a human labelled this work and that the label is a hint about the sort of change, alongside
   everything else it reads. **Do not enumerate "a `bug` needs a developer and a QE"** — that is the
   lookup table this spec rejects, smuggled into a prompt. A reviewer greps the prompt for the kind
   vocabulary; more than one occurrence of any kind name is the failure.
   - The vocabulary also grew by one in `tasks/01`: `security_compliance` is now a legal answer, and
     the prompt's persona list must include it or the drop at line ~407 will discard it.
4. **`_compute_and_store_required_personas`** (`agent_core/cli/dossier.py:345`) reads the two new
   dossier columns and passes them through. Its existing best-effort, opens-no-gate behaviour is
   unchanged (ADR 0100 §3, Review Note 7 of spec phase-d/19).

**Verify Checkpoint A's criteria 1–4 below in full before starting Checkpoint B.**

### Checkpoint B — level-1 becomes the one intake screen

5. **`LEVEL_1_DECISION_PERSONA` becomes `LEVEL_1_ELIGIBLE_PERSONAS`** —
   `("architect", "product_manager", "tech_lead")` — plus the org admin as the existing tier-1b
   substitute ([ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5),
   which `_require_assigned_or_substitute` already grants and which needs no change.
   - **Any ONE eligible signer resolves it. This is not multi-signature** (VD8). No new column, no
     signature count, no quorum. `approvals.resolved_by` records who acted, exactly as now.
   - **Scope the widening to the `level_1_decision` type only** (Review Note 3).
     `_require_assigned_or_substitute` is shared by `feature_scope`, `feature_spec`, `test_coverage` and
     `ux_intent`; widening it in place would make each of those resolvable by three personas and would
     silently delete ADR 0100's point. Add the eligible-set check as a level-1-specific branch or a
     distinct function — and prove the other four are untouched (criterion 6).
6. **The requester may not resolve their own request** (VD8). Compare the resolving `Identity` against
   `dossiers.requested_by` and refuse with a 403 in the same shape as the existing urgency self-raise
   refusal. **An admin acting as substitute is still refused if they are the requester** — substitution
   covers "nobody eligible is available", not "I approve my own work".
7. **The level-1 screen shows the write-up and accepts a kind correction.** The approval's
   `patch_data.dispatch` already carries the computed persona set with reasons (ADR 0100 §3); add
   `request_text`, `work_kind` and `requested_by`. The signer may edit the persona set (already built)
   **and** correct the kind before approving; a corrected kind is written back to `dossiers.work_kind`
   on approval, and the correction is recorded the way the persona set's `history` already is.
   - **A corrected kind does not re-run Checkpoint A's computation.** The signer is editing the ratified
     answer directly, which is exactly what ADR 0100 §3 already lets them do for personas. A re-run
     would be a second LLM call inside an approval handler, and the hosted app never executes
     ([ADR 0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)).
8. **SPA:** `agent_monitoring/frontend/src/pages/Approvals.tsx` (and `Dossier.tsx` where the level-1
   card renders) shows the requester's write-up, the kind as an editable select, and who raised it.
9. **Reconcile the doc sections the `docs_sync` hook names** — at minimum `docs/product/personas.md`
   (who can resolve level-1 changed), `docs/product/hitl-decision-model.md`,
   `docs/product/approval-model.md`, `docs/constitution/product/map/05-surface-map.md` and
   `docs/status/backend-ui.md`.

## Evaluation Criteria

**Criteria 1–4 are Checkpoint A and are verified before Checkpoint B begins.**

1. **The two inputs reach the prompt.** Call `compute_required_personas` against a stub `LLMClient`
   that captures its `user_content`, with `work_kind="security"` and a request text. Paste the captured
   prompt showing both under their own headings.
2. **An absent kind renders as absent, not as a default.** Same call with `work_kind=None` — the
   captured prompt says the kind is absent and contains the word `feature` **zero** times as a kind
   value. Paste it.
3. **The prompt contains no kind→persona rules** (Review Note 1). For each of the nine kinds,
   `grep -c` its literal in `agent_core/agents/product_understanding.py` — every count is **≤ 1**
   (the vocabulary listing itself). Paste the nine counts.
4. **`security_compliance` survives the vocabulary drop.** Feed a stub response containing
   `security_compliance` and assert it is in the returned `required_personas` — the warning at
   line ~407 does **not** fire. Paste the result and the absence of the log line.
5. **Any one of three personas can resolve level-1, and a fourth cannot.** Four real
   `POST /api/dossiers/{id}/level-1` calls as: an assigned `architect` ⇒ **201**; a `product_manager`
   ⇒ **201**; a `tech_lead` ⇒ **201**; a `qa_test_owner` who is not an admin ⇒ **403**. Paste all four
   status codes and bodies.
6. **The widening did not leak to the other four gates** (Review Note 3). A `product_manager` who is
   not assigned and not an admin attempts to resolve a `test_coverage` gate ⇒ **403**, exactly as
   before this task. Paste it. Then paste
   `python -c "from agent_monitoring.api._helpers import DOSSIER_GATE_TYPES as t; print(t)"` — unchanged.
7. **The requester cannot self-approve.** The user who raised the request attempts level-1 ⇒ **403**.
   Repeat with that same user holding the org **admin** role ⇒ still **403**. Paste both.
8. **The write-up and kind are on the approval.** `GET /api/approvals` (or the level-1 detail read)
   returns `patch_data.dispatch` containing `request_text`, `work_kind` and `requested_by`. Paste the
   JSON.
9. **A kind correction persists and is recorded.** Approve level-1 with a corrected kind; then
   `GET /api/dossiers/{id}` shows the new `work_kind`, and the stored record carries the prior value.
   Paste both reads. Confirm no LLM call was made during the approval (no new `runs` row, no provider
   call in the log).
10. **The two-touchpoint cap holds.** Count the approvals a dossier opens from request to close under
    an **empty** ratified set: exactly **two** — `level_1_decision` and the close-time drift check
    (VD5, VD6). Paste the `approvals` rows for one such dossier. This is the hotfix path; if it shows
    three, the spec has broken ADR 0094 §7 and you must stop and report it.
11. **Test suite.** `uv run pytest` — report the real count against `tasks/02`'s closing count. No new
    tests (K7).
