# Spec Plan: every agent-drafted baseline section is an anchored change list

**Unit:** gap **G4c** (extension) — catalogued in [unit-catalog.md](../../../../roadmap/unit-catalog.md) § Cross-cutting gaps still open

**Status:** `built` · 2026-09-19 · `tasks/01`–`03` built in one grouped session · gap G4c extension · stream `agent-context` ·
[ADR 0170](../../../../decisions/0170-every-agent-drafted-baseline-section-is-an-anchored-change-list-applied-through-one-shape-agnostic-core.md) · three task files, one grouped session · no migration

---

## Start here

| Session | Task files | Migration |
|---|---|---|
| A | [tasks/01](tasks/01-the-shared-core-and-section-01.md) → [tasks/02](tasks/02-sections-03-and-05.md) → [tasks/03](tasks/03-section-11-and-the-old-path-removed.md) | none |

Verify each task file's Evaluation Criteria before starting the next one. For tasks 01 and 02 use
non-pytest signals (import and registry checks, a scratch repro with a fake LLM). The user asked for
the full `uv run pytest` to run **once, at the end** of task 03. Expected count at close-out: 681
(the baseline in CLAUDE.md §8), minus the 2 rewritten tests, plus the new cases in
`tests/agent_core/test_baseline_deriver.py` (tests were requested on 2026-09-19, which satisfies K7).

## Why

ADR 0169 anchored §12, and on prod §12 then kept 38 of 38 terms. On the same trigger, §01 and §03
were still drafted from scratch and rewrote themselves wholesale (`proddb-review-2026-09-19-report.md`).
This spec moves every agent producer onto one shape-agnostic core ([ADR 0170](../../../../decisions/0170-every-agent-drafted-baseline-section-is-an-anchored-change-list-applied-through-one-shape-agnostic-core.md)).

## Decisions Required Before Implementation

None. Every row is closed by ADR 0170 and by the Verified Decisions below.

## Verified Decisions

- **VD1** — The shared core lives in `agent_core/baseline_ops.py` and has no section branch.
  `SECTION_SHAPES` maps `12` to the glossary adapter and `01`/`03`/`05`/`11` to the prose
  adapter, each with its fixed heading set. `derive()` raises for a section that has no adapter.
- **VD2** — §12's prompt, repair prompt and `prompt_version` (6) are unchanged, so its digest does
  not move.
- **VD3** — The targeted edit to `product_import.derive_section_05_from_roster` is allowed
  (user, 2026-09-19). It now passes the stored text and the repair client, writes telemetry, and
  writes nothing when the change list is unusable. Its signature is unchanged.
- **VD4** — `_parse_derived` and the whole-section branch are deleted (user, 2026-09-19).
  `cli/reporting.derive_and_report_baseline_section`, which has only test callers, gets a guard:
  when `text is None`, it posts nothing.
- **VD5** — About 7 new tests plus 2 rewritten ones (user, 2026-09-19). No test runs until the end
  (user instruction).
- **VD6** — One live planner call each for §01 and §12 against a local fixture, to check the
  `Follow-up` case (user, 2026-09-19). It writes to no database.

## Review Notes

1. **Keep-only must return the stored text byte for byte for the prose shape too.** A re-render
   that looks the same still changes the content hash, bumps the version and stales the signature.
2. **Untouched subsections are copied from the stored text as line slices.** They are never
   re-rendered.
3. **Adding a heading outside the section's set is rejected, and so is dropping a required
   heading.** Otherwise "these headings and nothing else" drifts one run at a time.
4. **§05 must not crash on `text is None`.** Before this spec, `derive_section_05_from_roster`
   passed `derived.text` straight into the upsert.
5. **§10 is untouched.** It has no adapter, no prompt and no producer. The `assemble_input_document("10")`
   raise stays.
