# Spec Plan: The product ontology & the onboarding interview

**Unit:** D6 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d6--the-product-ontology-and-the-onboarding-interview)

**Status:** `built` · 2026-09-01 · unit D6 · tests 377 · decisions closed 2026-09-01 · stream `agent-context` · [ADR 0071](../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) + [ADR 0077](../../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md). `tasks/01` (Planned Scope 1–4) and `tasks/02` (Planned Scope 5–8) **built and verified 2026-09-01**. `tasks/03` (Planned Scope 9–10: admin checklist + progress surface, prerequisite surfacing, onboarding sequence, and — closing the `tasks/02` open item — one product profile per org auto-provisioned and wired into `cmd_onboard_repo`) **built and verified 2026-09-01**. `repo_connections` write-through for the `repo_urls` field remains deferred (Planned Scope row 7 🟡). SPA not live-browser verified (no browser automation in the build sandbox) — `npm run build` + `pytest` green. See `docs/status/phase-d-implementation-log.md` for all three entries.

---

## Start here

Delivers an authored, version‑ed product ontology and an LLM‑run onboarding interview that elicits the required product information from a non‑technical admin, storing answers in a hosted `product_profile`. Completeness is measured deterministically against the schema and each answer must be ratified by a human. This replaces the current onboarding which collects almost nothing, forcing admins to guess and leading to missing or incorrect configuration.

The interview auto‑detects values from the repo, proposes them for confirmation, and writes through to authoritative config surfaces while keeping the profile as the record of what was asked.

---

## Review Notes

Regressions that pass a naive reading of the Success Criteria — read these before reviewing.

1. **A second config system is the failure mode of this whole unit.** If the diff makes
   `product_profile_answers` the authoritative home for cloud provider, secret binding, installation
   id, ADO org/project or the repo list, it is wrong however well it tests (VD4). The profile records
   *that it was asked*; the value lives where P7 put it.
2. **"LLM-run interview" does not mean the LLM decides the schema.** If the model can emit a
   `field_key` that is not in the loaded artifact and it gets stored, VD1 is broken and completeness
   becomes unverifiable.
3. **Completeness must not be a number the model reports.** `A8`. It is computed from the schema and
   the stored answers, or it is wrong.
4. **An auto-detected value that is stored without the admin confirming it is a defect** (ADR 0071 §2),
   even though it makes the progress bar move faster.
5. **`status='ratified'` written anywhere except the approvals-resolve path** repeats the exact bug
   ADR 0047 §7 built a guard against. Reuse the guard; do not write a second writer.
6. **A `field_key` rename in a later edit silently orphans answers.** The Contracts section forbids it;
   check any ontology edit for renames rather than supersessions.
7. **Do not let this spec draft arc42 prose.** Feeding the profile into section drafting is a later
   unit. A diff touching `BaselineDeriver`, the prompt templates, or the derived section set has
   drifted out of D6.
8. **The interview must be resumable and idempotent.** An admin who closes the tab and returns must not
   be re-asked what they answered — this is what the ADR 0048 gating idea is being reused for.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| VD8 | P7's `PUT /api/orgs/{id}/runtime-config` is not rewritten to read from the profile | ADR 0071 §4 |

## Success Criteria

- `GET /api/ontology` returns the authored schema with a version, and every field carries `required`,
  a plain-language question, and `consumed_by`.
- A fresh product profile reports `completeness.overall == 0`; after answering every required field it
  reports `1.0`; the number is derived from the schema, not stored.
- An interview answer with an unknown `field_key` is rejected.
- An answer whose home is `org_runtime_config` appears **there**, and the profile records it as asked —
  the value is not duplicated as an authoritative second copy.
- No answer row reaches `status = 'ratified'` without a resolved approval and a
  `ratified_against_version`.
- A secret-shaped answer value is rejected with the same message class as
  `_validate_binding_reference`.
- An admin can see, in the SPA, what is answered, what is missing, and what awaits their signature.
- Question count and time-to-complete for one full interview are recorded in the implementation log.
- `uv run pytest` passes at or above the recorded baseline.

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
