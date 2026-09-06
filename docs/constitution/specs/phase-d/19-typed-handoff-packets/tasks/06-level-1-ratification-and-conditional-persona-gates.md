# Task 06 — ratification at the level-1 gate; persona gates become conditional; `ux_designer` joins

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D10 · **Governing ADR:** [0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3/§4/§5/§6 · **Migration:** none

## ⚠️ Before you start

- **`tasks/05` must be done first**, with its criteria verified. **This is the largest task in the
  unit** — it changes the ordering of a path that shipped on 2026-09-06. If the session cannot hold it
  *and* verify it, say so before starting.
- Read ADR 0100 **§3** (ratification, and why the pass never self-applies), **§4** (why this *preserves*
  ADR 0094 §7 rather than breaking it), **§5** and **§6** (re-computation supersedes).
- Read the spec's **Review Notes 7, 8, 9 and 11**. Note 9 in particular: existing tests assert gates
  exist immediately after dossier creation, and **those assertions become wrong**. Change them
  deliberately with the reason in the diff — never delete a test to make a suite green.
- Read, in the source: `_open_dossier_scope_and_spec_gates` (`agent_core/cli/dossier.py:314`),
  `LEVEL_1_DECISION_GATE` and `_approve_level_1_decision` (`agent_monitoring/api/_helpers.py:912`),
  `DOSSIER_PERSONAS` / `DOSSIER_GATE_TYPES` / `ALLOWED_ORG_PERSONAS`, `_maybe_open_closing_gate`,
  `_enqueue_auto_decision_if_delegated`.
- **ADR 0094 §7's cap of two mandatory touchpoints is preserved by this task, not raised.** If your
  implementation ends with a third *unconditional* stop, you have implemented something else.

## Steps

1. **The level-1 dispatch payload gains the computed set.** `patch_data.dispatch` grows
   `required_personas` with each persona's reason, and the `over_inclusive` marker, rendered so the
   architect signer sees why each is proposed.
2. **The signer may add or remove.** The approve call accepts a ratified set; absent one, the computed
   set stands as proposed. The ratified set is stored on the dossier.
3. **Persona gates open on level-1 approval, and only for the ratified set.** Move
   `_open_dossier_scope_and_spec_gates` out of dossier creation
   (`agent_core/cli/dossier.py:184` and `:293`) and into `_approve_level_1_decision`, opening one gate
   per ratified persona — `feature_scope` for `business_stakeholder`, `feature_spec` for
   `product_manager`, `test_coverage` for `qa_test_owner`, the §11/§12 ratifications for `tech_lead` and
   `domain_expert`, and the new `ux_intent` gate for `ux_designer`.
4. **An empty ratified set opens zero gates and the dossier still reaches close.** This is the
   dependency-bump path and it must work end to end.
5. **`ux_designer` joins `DOSSIER_PERSONAS`** — dossier vocabulary only. It does **not** join
   `ALLOWED_ORG_PERSONAS`; `architect` is the precedent and this follows it exactly.
6. **Auto coverage narrows in reach, not in mechanism.**
   [ADR 0053](../../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)'s
   standing delegation still resolves a gate from a model recommendation attributed to the enabling
   admin — but only for a persona the ratified set required. `_enqueue_auto_decision_if_delegated` moves
   with the gate opening and is otherwise untouched.
7. **Re-computation supersedes.** A materially changed feature description may re-run the pass, which
   opens a **new** `level_1_decision` superseding the old. Gates already resolved stay resolved; gates
   for dropped personas are **withdrawn with a reason**, never deleted.
8. **The pass never self-applies.** There is no input, confidence value or config under which a persona
   gate opens without a resolved `level_1_decision`.
9. **SPA.** `Dossier.tsx` renders the proposed set at the level-1 gate with add/remove and each reason,
   and afterwards shows the ratified set with which gates it opened.
10. **Docs.** `docs/product/hitl-decision-model.md` — rows 1–6 stop describing a fixed pipeline and
    become the vocabulary a computed set draws from; add `ux_designer` as its own row.
    `map/03-runtime-flows.md` gains the re-ordered flow. `docs/architecture/06-runtime-view.md` **only
    if** the scenario's story changed for a reader.

## Evaluation Criteria

- A dossier created with a ratified set of `{business_stakeholder, product_manager}` has, immediately
  after creation and **before** level-1 resolves, exactly **one** approval — the `level_1_decision`.
  Show the approval rows.
- After approving that level-1, the dossier has exactly the two persona gates and no others. Show them.
- A dossier whose ratified set is **empty** opens **zero** persona gates after level-1 approval, and
  reaches close successfully. Show the full approval list at both points and the close.
- **No branch opens a persona gate without a resolved level-1.** Enumerate every call site of the gate
  opener in the test and assert each is reached only from `_approve_level_1_decision`. Show the
  enumeration.
- The number of **unconditional** human stops in a feature's normal path is still **two** — level-1 and
  the close-time drift check. A test asserts that a dossier with an empty ratified set passes through
  exactly those two and no more.
- `ux_designer` is in `DOSSIER_PERSONAS` and **not** in `ALLOWED_ORG_PERSONAS`. Assert both, and assert
  the `ALLOWED_ORG_PERSONAS` tuple is otherwise byte-identical to before.
- A standing auto delegation for a persona **not** in the ratified set enqueues **no**
  `auto-persona-decision` job. Assert the job table is empty.
- A superseding level-1 leaves resolved gates resolved and marks dropped personas' open gates
  `withdrawn` with a reason. Show the rows before and after.
- Every test whose assertion changed because gates moved is listed by name in the log entry with the
  reason. **A test deleted rather than corrected fails this criterion.**
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Upload and shape review (`tasks/07`). Any admission check — unit **D11**. Decision verbs and RICE —
unit **D12**. Re-deciding D8's dispatch computation, its over-inclusiveness or its architect assignment.

## Close the loop

Part of session **B3** with `tasks/05` — **one** dated entry in
`docs/status/phase-d-implementation-log.md` covering both task files, their Steps and both sets of
criteria with real signals. `hitl-decision-model.md` and `map/03` reconciled. Name where session **B4**
starts, and state plainly which of `tasks/06`'s criteria you could not verify, if any.
