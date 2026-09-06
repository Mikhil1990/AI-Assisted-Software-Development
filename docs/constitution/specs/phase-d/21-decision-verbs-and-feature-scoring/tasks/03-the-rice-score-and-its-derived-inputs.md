# Task 03 — the versioned RICE row, and the three inputs an agent may derive

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D12 · **Governing ADR:** [0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §4/§5 · **Migration:** one

## ⚠️ Before you start

- **Session B1 (`tasks/01`+`02`) must be done first**, with every criterion of both verified.
- Read ADR 0102 **§4** (the four inputs and which are derived) and **§5** (value and risk stay separate).
- Read the spec's **Review Notes 7, 8, 9 and 10** — all four are about this task.
- Read, in the source: `BlastRadiusScore` (`agent_core/context/context_bus.py`) — it is the risk score
  and it is **not** to be extended; `agent_monitoring/benchmark.py` for the deterministic-derivation
  shape; D10's `packets.producer` and shape-review verdicts, which Confidence reads.
- **No LLM is in this path.** Every derived input is computed deterministically
  ([ADR 0006](../../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)).
- Determine the current Alembic head and revise from it.
- Record `uv run pytest` before your first edit.

## Steps

1. **Migration:** a `feature_scores` table keyed to the dossier — `id`, `tenant_id`, `dossier_id`,
   `version`, `reach`, `impact`, `confidence`, `effort`, the computed `rice`, and per-input
   `*_source` (`derived｜human`), plus `created_by` and `created_at`.
   `UNIQUE(dossier_id, version)`. **A re-score inserts; it never updates.**
2. **Derive Effort from the task graph** — the count and shape of the dossier's task files or planned
   steps, normalised onto the scale. Deterministic; show the formula in a docstring.
3. **Derive Confidence from packet provenance** — signed `agent` packets raise it; `absent` packets and
   `thin`/`missing_fields` uploads lower it. Deterministic, and it reads exactly the same signals the
   yellow computation does, without importing yellow's verdict.
4. **Derive Impact partly from the CIA blast radius** — read `BlastRadiusScore`, do not modify it, and do
   not write anything back into it.
5. **Reach is human-only.** It starts empty. There is no default, no derivation and no fallback; a score
   with no Reach has no `rice` value and says so.
6. **Every derived input is human-editable**, and editing one records `*_source = human` for that input
   only. The split must be readable from the row alone.
7. **No threshold, anywhere.** Nothing compares `rice` to a constant, sorts to hide low values, warns,
   or refuses.
8. **Docs.** `map/04-data-contracts.md` gains the table; `docs/architecture/10-quality-requirements.md`
   gains a line distinguishing the value score from the risk score.

## Evaluation Criteria

- A score row for a fixture dossier has `effort`, `confidence` and `impact` populated with
  `*_source='derived'` and `reach` empty with no `rice` computed. Show the row.
- Entering Reach computes `rice` = (R × I × C) ÷ E and records `reach_source='human'` while the other
  three stay `derived`. Show the row before and after.
- Editing a derived input flips **only that input's** source to `human`. Show the row.
- **Re-scoring inserts a new version:** the score a decision was made against is still fetchable by
  version after two re-scores. Show all three versions.
- **No threshold exists:** `grep` the new code for any comparison of `rice` against a numeric literal and
  show none. Show the grep and its output.
- **Value and risk are separate:** `BlastRadiusScore` is unchanged (`git diff` touches it not at all),
  and the API response carries two distinct objects with no blended field. Show the response.
- The derivations are deterministic: computing a score twice on identical inputs gives identical values,
  and `grep` shows no LLM client is constructed in this path.
- `uv run alembic upgrade head` / `downgrade -1` / `upgrade head` completes clean.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Rendering the score (`tasks/04`). DORA or cycle-health metrics. Any gate, warning or sort driven by the
score. Modifying `BlastRadiusScore` or Change Impact.

## Close the loop

Part of session **B2** with `tasks/04` — one dated entry covering both. **Verify every one of this
task's criteria before starting `tasks/04`.**
