# Spec Plan: §12 is drafted as an anchored change list that code applies

**Unit:** gap **G4c** — catalogued in [unit-catalog.md](../../../../roadmap/unit-catalog.md) § Cross-cutting gaps still open

**Status:** `built` · 2026-09-19 · `tasks/01` built in one session · gap G4c · stream `agent-context` ·
[ADR 0169](../../../../decisions/0169-baseline-section-12-is-drafted-as-an-anchored-change-list-applied-by-code.md) ·
one task file, one session · no migration

---

## Start here

| Session | Task files | Migration |
|---|---|---|
| A | [tasks/01](tasks/01-the-planner-the-applier-and-the-repair-tier.md) | none |

Expected test count at close-out: the pytest baseline recorded at the start of the session, plus
the new cases in `tests/agent_core/test_baseline_deriver.py` (tests were requested by the user on
2026-09-19, which satisfies K7).

## Why

Evidence: `proddb-review-2026-09-19-report.md` §3.2–3.3 and ADR 0169 § Context. A second repository
joining a product redrew §12 from scratch, keeping 18 of 32 terms. The prompt never saw the stored
text.

## Decisions Required Before Implementation

None. Every row is closed by ADR 0169.

## Verified Decisions

- **VD1** — Only §12 is anchored (`ANCHORED_SECTIONS = ("12",)`). §01/03/05/11 are unchanged.
- **VD2** — A stored term the list does not mention is kept. A `drop` needs evidence.
- **VD3** — If the list is unusable after one repair, nothing is written for §12 in that run.
  The next run retries (user decision, 2026-09-19).
- **VD4** — The applier rejects an add or amend whose `backticked` span is not in the input
  document's strings. Only that op is rejected (user decision, 2026-09-19).
- **VD5** — The repair key is `baseline_ops_repair`, class C, Nemotron Lightning, set in both
  `config/local.json` and `config/config.example.json`.
- **VD6** — Telemetry goes into `model_pass_telemetry` with no migration. Pass kinds are
  `baseline_draft:<section>` and `baseline_ops_repair:12`.
- **VD7** — Pytest cases are added. The user asked for them.

## Review Notes

1. **An empty or keep-only list must return the stored text byte for byte.** It must not be a
   re-rendered table that looks the same. A re-render changes the content hash, bumps the version
   and stales the signature, which is exactly the churn this spec removes.
2. **A `drop` with no evidence must not drop.** The model's easiest way to churn is to drop without
   a reason.
3. **The repair must never add ops.** Check every repaired op against the raw planner reply. A
   passing schema check is not enough.
4. **The digest is computed from the input document only.** Feeding the stored text into the
   digest would make every write change the next digest, so the gate would never match again.
5. **An unusable list writes nothing**, not even the digest. Writing the digest would stop the next
   run from retrying.
