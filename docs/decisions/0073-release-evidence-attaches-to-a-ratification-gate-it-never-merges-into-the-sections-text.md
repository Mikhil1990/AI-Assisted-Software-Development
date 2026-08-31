# 0073. Release evidence attaches to a ratification gate; it never merges into the section's text

**Status:** Accepted
**Date:** 2026-09-01
**Builds on:** [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(per-section content-hash versioning, no materiality judgement), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(staleness is surfaced, never enforced), unit **D3** / `agent_monitoring/staleness.py` (the `stale`
mechanism this decision rides on top of, untouched).
**Scopes:** unit **D4** in [roadmap/unit-catalog.md](../roadmap/unit-catalog.md); spec
[phase-d/14](../constitution/specs/phase-d/14-release-signoff/spec-plan.md).
**Answers:** the §11 half of `blocks/sre.md`'s named seam ("D4 must … attach it to the §11 `Section`
version").

## Context

[`blocks/sre.md`](../architecture/blocks/sre.md) names a seam R10 (`agent-cli sre-digest`) left open:
the SRE reliability digest is written to `audit_reports(kind="reliability")`, an independent Activity
record, on an independent cadence — on demand, no scheduler (ADR 0068). Section 11 Risks already has
its own `baseline_sections` row, derived by Change Impact + Incident Learning on a *different*
cadence (a dossier merge or a PR run). D4's release sign-off needs the reliability digest visible to
the SRE/Ops signer at the moment they ratify §11, but the digest and the section's own derivation are
two independently-triggered artifacts with no natural single "version" between them.

Two shapes were available: fold the digest into §11's derived text (a third input alongside Change
Impact and Incident Learning, requiring a `BaselineDeriver` re-derivation and possibly a
`prompt_version` bump), or record it as evidence attached to the ratification act itself, leaving the
section's own text and version untouched.

## Decision

**A release sign-off attaches the latest relevant evidence to the `section_ratification` gate it
opens. It does not rewrite, re-derive, or version-bump the section it is evidence for.**

- When D4 opens a `section_ratification` gate on section 11, it looks up
  `db.get_latest_audit_report(conn, kind="reliability", tenant_id=org_id)` and records that report's
  id in the gate's existing `patch_data` payload (`audit_report_id`), alongside the
  `baseline_section_id` / `arc42_section` / `target_version` fields `create_section_ratification_approval`
  already carries (unit D1). No new column, no new table.
- The signer sees the section's own derived text (as Change Impact + Incident Learning last wrote it)
  **and** the attached reliability narrative side by side. Approving the gate ratifies the section's
  text against its own `version`, exactly as D1 built it — the attached evidence is context for the
  human decision, not an input that changes what is being signed.
- **Section 11's `version` moves only when its own derivation changes.** A new reliability digest
  attaching to a fresh gate does **not**, by itself, bump §11's `content_hash` or `version` — it is not
  a re-derivation. If a later gate is opened against a still-current §11, it may carry a *different*
  attached `audit_report_id` than an earlier one did, and that is fine: the attachment is a property of
  the gate (the sign-off act), not of the section.
- **This generalizes**, not a one-off for §11: any future case where a differently-cadenced signal
  needs to inform a ratification decision without becoming part of the ratified text follows the same
  shape — attach to the gate's `patch_data`, leave the section alone.

## Rejected alternatives

- **Fold the reliability digest into §11's `assemble_input_document`, re-derive through
  `BaselineDeriver` at release-sign-off time.** Rejected: it makes two unrelated triggers (a real
  code/incident change, and an on-demand SRE digest that may not have changed anything) both capable
  of bumping the same section's version, which makes the version history unreadable — "why did §11 move
  to v5?" would no longer have one answer. It also makes a release sign-off implicitly force a
  re-derivation as a side effect, which was never true of ratification anywhere else in the built
  system (ADR 0047 §1: ratification never forces derivation).
- **A whole-baseline snapshot object that bundles §07/§11 text + the digest into one signed
  artifact.** Rejected on the same grounds ADR 0047 already rejected a whole-baseline version: "ratifying
  the baseline as a whole is not a thing." A release sign-off is two section ratifications, not a
  third kind of object (see the companion decision on gate shape, recorded as a Verified Decision in
  phase-d/14).

## Consequences

- **No migration.** `patch_data` is already a free JSON payload column on `approvals`; `audit_report_id`
  is one more key in it, read only by the code that renders a `section_ratification` gate's detail view.
- **`get_latest_audit_report` stays tenant-scoped, not repo-scoped** (it takes no `repo_connection_id` —
  `audit_reports` has none). For an org with more than one connected repo, D4's attach can surface the
  wrong repo's digest. Accepted as a named limitation for v1, recorded in phase-d/14's Risks — the same
  gap already exists un-remarked in R6/R8/R10's Track C build, and fixing it (adding
  `repo_connection_id` to `audit_reports`) is in phase-d/14's Planned Scope as a small additive piece
  because D4 is the first consumer for which the gap is load-bearing, not because this ADR requires it.
- **A stale §11 ratification's fresh gate (unit D3) re-attaches the then-latest digest**, independent
  of whether the digest is why the section staled. `recompute_section_staleness` is untouched by this
  decision — it still triggers purely on `version`, per ADR 0039/0035.
