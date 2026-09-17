# Spec Plan: §11 is derived from the product's incidents; §10 stops being derived from a dossier

**Unit:** gap **G4b** — catalogued in

**Status:** `built` · 2026-09-15 · all three task files built 2026-09-15 (session A `tasks/01`+`tasks/02`, session B `tasks/03`) · gap G4b · stream `agent-context` ·
[ADR 0136](../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md),
VD1–VD**10** · no migration · §11 derives product-scoped from the mirrored incident corpus; §10's
dossier derivation is deleted; the `test_coverage` gate carries its own dossier's Feature Build
evidence in `patch_data.build_evidence` (ADR 0073's shape) and its auto-persona verdict reads that,
failing closed when absent. **One criterion was superseded in-session — see VD10.** `uv run pytest`
owed to the user (no new tests, K7).

---

## Start here

This spec makes §11 (Risks & Technical Debt) product‑scoped, deriving it from the mirrored incident corpus instead of a per‑dossier source, and stops §10 (Quality Requirements) from being agent‑derived, falling back to the existing hand‑authored path. The `test_coverage` gate now attaches build‑run evidence and reads its own dossier’s evidence. No new trigger or migration is added; existing rows stay in place and only the product‑scoped derivation bumps version when the incident corpus changes.

---

## Review Notes

The regressions that pass a naive reading of the success criteria. **Read these now, not at review
time.**

1. **A digest that never matches is the whole bug arriving by another route.** The headline criterion
   is that a *second* derivation with no input change returns `skipped: True` with `version`
   unchanged. Sort every collection by a stable key **at the loader** — `list_repo_connections`
   orders by `created_at DESC`, and `get_doc_mirror_files` has its own order — or adding any
   unrelated repository moves §11's digest and the fix is cosmetic only.
2. **A repository with no `incidents/` directory appears as a named entry with an empty file list,
   never omitted.** Omission reads to the model as "this repository does not exist" — the same trap
   ADR 0135's Review Note 3 names for READMEs. A *product* with no incidents anywhere is the separate,
   legitimate case in Review Note 3.
3. **A product with no incident files at all must not draft an empty or invented §11.** Assemble the
   document, gate it, and if the corpus is empty across every connection, **skip the derivation and
   write no row** — a truthful absence (ADR 0136 § Consequences). Do not draft "no known risks" prose,
   and do not crash.
4. **Do not filter the corpus to one PR's files, and do not reach for `IncidentLearningAgent`.** That
   agent reads the *clone's* `incidents/*.md` and matches them against modified files
   (`agent_core/agents/incident_learning.py:86–98`) — it is the dossier-scoped path being removed.
   §11's new input comes from `doc_mirror_files` through the DB, with no clone and no agent.
5. **Deleting §10's derivation without `tasks/03` leaves the auto-verdict reading an abandoned row.**
   `tasks/02` removes the write; `tasks/03` removes the read. If session B is not going to happen,
   say so before starting session A rather than shipping the window between them.
6. **`cmd_open_dossier`'s own credential hard-fail stays.** Change Impact still needs a model and
   still exits 1 without one (`agent_core/cli/dossier.py:194–200`). Removing the baseline derivation
   must not quietly relax that check — the section derivation is what leaves, not the gate on the
   agents.
7. **Do not touch §05, §07, or 01/03/12.** §07 keeps its own sibling path
   (`infra-audit --report-baseline`, findings-based digest); §11 does **not** get folded into it and
   does **not** get an on-demand trigger of its own (ADR 0136 § Consequences).
8. **The `test_coverage` gate may be opened when no build run matched.** `state["10"]` is already
   `waiting_for_build` in that case (`agent_core/cli/dossier.py:292`). The attached evidence is then
   absent, and the auto-persona path must fail closed on absent evidence exactly as
   `_parse_auto_verdict` fails closed on an unparseable verdict (ADR 0053 §4) — never "no evidence,
   therefore approve".

---

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| **VD10** | **Closed 2026-09-15 during session A, by the user, on evidence.** `tasks/01` criterion 5 and spec-level criterion 2 — *"adding a connection with no `incidents/` directory does not move §11's `input_digest`"* — **cannot both hold with Review Note 2** and are **superseded**. Review Note 2 requires an incident-less connection to appear as a *named entry with an empty list*; naming it puts its `repo_connection_id` and `remote_url` into the document, so the digest necessarily moves. The only implementation satisfying the criterion is omitting incident-less connections — the exact trap Review Note 2 and ADR 0135 Review Note 3 both name. **Review Note 2 governs; the criterion is wrong.** Verified on the shape `tasks/01` mandates copying: adding a README-less connection already moves §01's digest today (`sha256:1d746fc9…` → `sha256:9295ed3b…`), so the criterion asked §11 to behave unlike its own sibling. Connecting a new repository therefore bumps §11 once — a real, rare input change. The gap being closed (per-dossier churn) is unaffected and is fully verified. |

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
