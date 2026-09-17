# Spec Plan: Onboarding & First-Run Experience



**Status:** `built` · 2026-08-24 · task 01 (connect, ephemeral indexing, checklist, product-rules bootstrap) and task 02 (Feature Dossier schema, sequencing job, persona-gated ratification, dossier/ratification UI, webhook re-index, staleness indicator, next-steps handoffs) both built and verified

---

## Start here

This spec delivers a seamless onboarding flow for a newly‑signed‑in user: they connect a repository via the UI, the system indexes the codebase and builds a docs bridge while showing per‑step progress on a checklist. Product rules can be supplied or skipped with a quality warning. After indexing, a guided first‑run opens a Feature Dossier, runs the six built agents, and requires persona‑gated ratification (Product Manager, Domain Expert, Tech Lead, QA/Test Owner, Business Stakeholder) before a final go/no‑go. The feature exists to give users a complete, observable path from sign‑in to an agent‑generated report without using a terminal, and to surface partial progress and staleness warnings.

---

## Review Notes

When picked up: check that no second onboarding implementation appeared. The web flow must
drive `agent-cli deploy`'s code path — a parallel "web onboarding" module is the regression, and
it will drift within one phase.

**On the dossier flow specifically:** check that persona gating stayed confined to the five new/
extended `approvals` gate types this spec names. If a task drifts toward checking `persona` on any
other route or Phase D screen, that is R3 being silently re-opened — stop and point back to
[ADR 0022](../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md),
which authorizes this flow only. Also check that no `Section`/correspondence/staleness graph
appeared — that is the fuller [spec-ontology.md](../../../../vision/spec-ontology.md) mechanism,
explicitly deferred by D5, and building it here would be exactly the "speculative architecture"
the spec synthesizer forbids.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D3 | **Product rules are optional, with a visible quality warning.** Matches this spec's own "degrade, don't block" Contract and how `docs_relevant_to_files()` already falls back today. A template‑seed option is offered but never required | User | 2026-08-23 |
| D4 | **No in‑product demo repo in this spec.** The `dotnet/eShop` fork stays a phase‑0 dev fixture; Planned Scope item 8 is out of scope | User | 2026-08-23 |
| D6 | **Staleness policy: re‑index on webhook push, plus manual.** Reuses the existing `GitHubWebhookHandler` infrastructure (no new mechanism) and avoids the recurring per‑org scheduled‑compute cost this spec's own Risks section flags. No cron/scheduled re‑index | User | 2026-08-23 |

## Success Criteria

- [x] A new user goes from sign-up to a rendered agent report without opening a terminal —
      onboarding (connect → indexed → checklist) plus the Feature Dossier UI (`tasks/02`) close this
      loop end to end — **done 2026-08-24**
- [x] Every onboarding step's success, failure, or skip is visible on the checklist — **done, verified
      live 2026-08-24** (`tasks/01`)
- [x] Skipping product rules is allowed and its quality cost is stated — **done, verified live
      2026-08-24** (`tasks/01` step 6)
- [x] A stale codebase map is visible before it degrades a score — **done, verified live 2026-08-24**
      (`tasks/02` Steps 8–9): `repo_connections.last_push_seen_at`/`last_reindexed_at`
      (migration `0008`) drive a computed `stale` flag on `GET .../onboarding`, surfaced in Settings
- [x] ~~The web path calls the same onboarding code as `agent-cli deploy`~~ — **superseded by a
      corrected understanding recorded during `tasks/01` Step 1** (see Contracts § "No second
      implementation of map/product-rules generation"): `agent-cli deploy` is Phase 0's guinea-pig
      test-fixture pipeline (forks to the operator's account, injects a synthetic breaking change) and
      running it against a real org's repo would be wrong, not just non-compliant with D1/D2. The
      correct criterion, met: **the web path calls the same *reusable* functions `agent-cli deploy`
      calls** (`generate_codebase_map`, `generate_product_constitution`'s target path convention),
      via a new, narrowly-scoped ephemeral clone helper — not a second implementation of map/rules
      generation, and not a duplicate of `deploy`'s fork/commit/breaking-change machinery
- [x] A user can open a Feature Dossier, watch sections 01/03/12/11/10 fill in as the six agents
      run, claim a persona slot, and resolve every gate, ending on a Business Stakeholder go/no-go —
      **done and verified 2026-08-24** (`tasks/02` Steps 1–6 backend; Step 7 UI — `Dossier.tsx`,
      typechecked, built, and exercised live against the real API sequence, though not click-tested
      in a real browser — no way to drive one in this environment)
- [x] No user outside the dossier flow is ever blocked by a persona check — R3 holds everywhere else —
      **verified 2026-08-24** via grep (`tasks/02` Step 6)

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
