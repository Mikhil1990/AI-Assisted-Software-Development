# Task 02 — Move the 01/03/12 derivation off the clone

**Spec:** [phase-d/28](../spec-plan.md) · gap G4 · stream `agent-context`
**Governing ADR:** [0135](../../../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §2, §3, §6
**Session unit:** this task file alone. **No migration** (VD8).

---

## ⚠️ Before you start

- **`tasks/01` must be done and every one of its Evaluation Criteria verified.** This task deletes the
  old derivation path; if `01`'s document was never checked against a two-connection fixture there is
  nothing to fall back to.
- Read ADR 0135 §2 and §3, and this spec's **Review Notes 1, 4, 5 and 6**.
- Read `agent_core/agents/product_import.py:357–473` — `_maybe_derive_section_05` and
  `derive_section_05_from_roster`. **That pair is the template**: the gate check, the upsert, the
  `prior_version` comparison, the D3 staleness recompute, the `logger.warning` on a staleness failure.
  Copy it; do not improve it, and do not modify it (VD6).
- Read `agent_core/cli/onboard.py:378–391` (where `derive_baseline` is wired into `RepoOnboarder`) and
  `:857–901` (the function you are removing from that path).
- Settle first, and say which you chose in the implementation log: **where the single-repository and
  re-index triggers fire.** `import-product` has an obvious end (`_maybe_derive_section_05`'s call
  site); a lone `onboard-repo` and a re-index do not. Candidates are the end of `cmd_onboard_repo`'s
  `org_id and connection_id` branch, or the job-completion path. Pick one, use it for **both**, and
  name it — VD3 means there is exactly one derivation path, so there must not be one trigger for
  import and a different-shaped one for everything else.
- **What is not in scope:** `cmd_open_dossier`'s sections 11/10, `derive_and_report_baseline_section`
  itself, the spool, `agent-cli report-baseline`, and section 05 (Review Note 5, VD6).

---

## Steps

1. **Write the product-scoped derivation** for sections 01, 03 and 12 — DB-direct, one function,
   looping the three sections — in the shape of `derive_section_05_from_roster`: assemble
   (`tasks/01`'s document) → `compute_input_digest` → skip if the stored digest matches →
   `BaselineDeriver(...).derive` → `upsert_baseline_section` → `recompute_section_staleness` when
   `version` moved. **Reuse all four of those built functions unmodified** (VD4).
2. **Raise when no LLM credential is configured**, the way `_derive_onboarding_baseline_sections` does
   today — a green run with a silently empty product description is the worse state (Review Note 4).
3. **Remove the 01/03/12 derivation from the onboarding path**: drop the `derive_baseline` closure and
   its wiring in `agent_core/cli/onboard.py`, and delete `_derive_onboarding_baseline_sections` and
   any helper that becomes unreachable with it (`_read_first_file`, if nothing else uses it — check).
   The docs-mirror step and the interview step stay exactly where they are.
4. **Wire the triggers**: the end of the ordered import (beside `_maybe_derive_section_05`), and the
   single trigger point you settled above for a lone onboard and a re-index.
5. Reconcile every doc section the `docs_sync` hook names — at minimum
   `docs/constitution/product/map/01-feature-map.md`'s onboarding-step row and
   `docs/constitution/product/map/03-runtime-flows.md`'s onboarding flow, which both describe baseline
   derivation as an onboarding step today.
6. Update the customer-facing expectation in `docs/help/onboarding.md` if it states that connecting a
   repository produces that repository's description.
7. Run the suite. Append the implementation-log entry (§2.3.1) and flip this spec's **Status** line to
   `built` — this is the last task file.

---

## Evaluation Criteria

Every one verified with a real signal before this task is called done.

1. **The gate holds.** Running the new derivation twice over a fixture product with no input change:
   the second call returns `skipped: True`. Signal: both return values printed; the second shows
   `skipped: True` and the `baseline_sections` row's `version` is unchanged across both. This is the
   headline criterion (Review Note 1).
2. **Two repositories converge.** Fixture product with two connections: derive, then simulate a
   re-index of connection A with no content change, derive again → `skipped: True`, `version`
   unchanged. Signal: the `version` value queried out of the DB before and after, printed, equal.
3. **A real input change still redrafts.** Change one connection's mirrored README, derive → not
   skipped, `version` incremented by exactly 1. Signal: both versions printed.
4. **A single-repository product works through the same path** (VD3, Review Note 6). Signal: the same
   three checks above run against a one-connection fixture.
5. `grep -rn "_derive_onboarding_baseline_sections" agent_core/` returns **nothing** (the function and
   every reference are gone).
6. `grep -rn "derive_baseline" agent_core/cli/onboard.py` returns **nothing**.
7. `grep -rn "derive_and_report_baseline_section" agent_core/` still shows `cmd_open_dossier`'s
   sections 11/10 caller, unchanged (Review Note 5). Signal: the grep output, and
   `git diff agent_core/cli/reporting.py` empty or limited to unrelated lines.
8. **The credential hard-fail survives the move**: calling the new derivation with no LLM credential
   configured raises, with a message naming the missing key. Signal: the raised exception printed
   (Review Note 4).
9. `git diff --stat agent_core/prompts/baseline/05/` empty and
   `derive_section_05_from_roster` unmodified in `git diff` (VD6).
10. `uv run pytest` at or above the count recorded at the start of the session, with the real number
    reported. **No new tests** (K7).
11. Every doc section the `docs_sync` hook named is reconciled, and the spec's Status line is flipped
    to `built`.
