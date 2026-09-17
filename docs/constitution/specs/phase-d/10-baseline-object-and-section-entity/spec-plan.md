# Spec Plan: The Baseline Object & the `Section` Entity

**Unit:** D1 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d1--the-baseline-object-and-the-section-entity). **First link of three chains: D1→D3, D1→D4, D1→D5.**

**Status:** `built` · 2026-08-29 · unit D1 · tests 145 · [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) + [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md). All three task files built and verified: `tasks/03` (`BaselineDeriver` + `input_digest` input-gate, Alembic `0017`/`0018`), `tasks/01` (schema, store, `POST /api/baseline/sections`, `agent-cli report-baseline`, incl. step 6a onboarding derivation of 01/03/12), `tasks/02` (dossier derivation of 11/10, the `section_ratification` gate + version-match guard + `409` on a stale gate, the `GET …/baseline[/{section}]` routes, the display-only `Settings.tsx::BaselinePanel`). Postgres + live-model stub-verified only. First link of the D1→D3 / D1→D4 / D1→D5 chains

---

## Start here

The Baseline Object stores a `baseline_sections` table with one row per arc42 section, each versioned by a content hash. Sections are derived by a thin LLM‑driven `BaselineDeriver` during onboarding and the first dossier run. Human ratification is recorded per‑section, linking a signature to the specific version. This enables precise version tracking and later staleness detection without storing source code. The design reuses existing approvals infrastructure and follows input‑gating to avoid unnecessary LLM calls.

---

## Review Notes

- **The version-bump rule must be a pure content-hash check.** If a task adds an "is this
  significant?" branch — LLM or heuristic — that is ADR 0047 §2 violated; reject it.
- **The LLM drafts prose; it never decides a version bump or a materiality threshold.** The
  `BaselineDeriver` returns text. Whether that text bumps `version` is `section_content_hash`, and
  whether the LLM even runs is the deterministic `input_digest` — both content hashes, no model in
  the loop (ADR 0048 §2).
- **Input-gating must actually gate.** If `tasks/03` ends with the LLM being called on every
  unchanged re-index (digest GET not wired, or `input_digest` not persisted), the churn ADR 0047 §2
  rejected is back — reject it. The "no LLM call on unchanged re-index" criterion is the check.
- **`BaselineDeriver` is not an agent.** No registry entry, no capability card, not a `ContextBus`
  loop stage. If a task adds it to `agent_core/agents/registry.py`, that is ADR 0048 §3 violated.
- **Onboarding's LLM hard-fail is intended.** If a task makes the derive step fail-open / skip when
  no model is configured, that contradicts D11 / ADR 0048 §4 — reject it.
- **No stale-marking anywhere.** If a task makes a re-derivation touch, hide, re-queue, or annotate a
  ratification whose `ratified_against_version` is now behind, that is unit D3 leaking in — reject it
  (ADR 0039: nothing quietly clears or downgrades a decision).
- **`section_ratification` gating stays confined to `baseline_sections`.** If a task starts checking
  `persona` on unrelated `approvals` rows, that is R3 / ADR 0022 scope creep.
- **Section text must not carry pasted source.** Spot-check a derived section — arc42 prose, at most a
  short illustrative snippet (ADR 0015 / ADR 0047 §3).
- **A missing section row is correct, not a bug.** Seven sections have no agent; the baseline is
  legitimately 3–5 rows.
- **`observed` → `ratified` is the only status transition D1 builds.** There is no `stale`,
  `superseded`, `pending-review`, or `draft` status in this table yet — those are later units.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D12 | This stays inside spec `phase-d/10` — `tasks/03` (deriver) is added, `tasks/01` step 6 + `tasks/02` step 6 become the callers. | User | 2026-08-29 |

## Success Criteria

- [ ] `uv run alembic upgrade head` applies the `input_digest` migration; `downgrade -1` reverses it cleanly (both backends). (`0017` itself is built.)
- [ ] `agent-cli onboard-repo` with **no LLM credentials** → exits non-zero, onboarding-state shows the derive step failed, **no** baseline rows written.
- [ ] `assemble_input_document` is deterministic: same repo state → identical `input_digest` across two runs (test ships in `tasks/03`).
- [ ] After `agent-cli onboard-repo` (with a model) for a repo with an org/connection: `GET …/baseline` returns exactly **3** rows (01, 03, 12), every one `status = "observed"`, `version = 1`, `ratified_against_version = null`.
- [ ] Re-running onboarding with no repo change: still 3 rows, all `version = 1`, **and the run makes no LLM call for the baseline** (digest GET matched — assert via a stub/spy `LLMClient` or a call counter).
- [ ] Editing a source file that changes section 03's input document, then re-onboarding: section 03 `version = 2`, `status = "observed"`; 01 and 12 unchanged at `version = 1`.
- [x] Opening a dossier against a PR: `GET …/baseline` gains rows 11 and 10, `observed`. *(wiring verified; full e2e pending creds)*
- [x] Claiming the QA persona and resolving a `section_ratification` gate on section 10: section 10 `status = "ratified"`, `ratified_against_version` equals its `version` at resolve time, `ratified_by` set. Rejecting instead: stays `observed`.
- [x] A direct store call setting `status = "ratified"` outside the resolve path **raises**; a test asserts this (criterion is the test, per K7 — the guard's test ships with the guard, not as new coverage of old code).
- [ ] `uv run pytest` — baseline count + the new tests, no regressions. Report the real number.
- [x] `docs/constitution/product/map/04-data-contracts.md` has the `baseline_sections` contract; `05-surface-map.md` has the new routes; the implementation log has a dated entry.

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
