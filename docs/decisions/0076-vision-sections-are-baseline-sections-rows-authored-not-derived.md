# 0076. A vision section is a `baseline_sections` row, authored instead of derived, ratified the same way

**Status:** Accepted
**Date:** 2026-09-01
**Closes:** [ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)'s
named-but-unspecified greenfield entry point.
**Builds on:** [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
(no authored ideal ever stands as a target the derived baseline is scored against),
[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only a human
ratifies; `observed` vs `ratified`; `ratified_against_version`),
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(per-section storage, content-hash version bump, `section_ratification` gate reusing `approvals`),
[ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(`produced_by` provenance label, input-gated drafting).
**Scopes:** unit **D5** in [roadmap/unit-catalog.md](../roadmap/unit-catalog.md); spec
[phase-d/14](../constitution/specs/phase-d/16-vision-section-for-greenfield/spec-plan.md).

## Context

[ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md) named the
vision section — "where there is no product to derive a baseline from, the org writes a vision
section... it is not a target the derived baseline is scored against" — but left every mechanical
question open: where it is stored, who signs it, and what happens to it once the product exists and
a derived baseline becomes possible. Unit **D5** cannot be specified without those answers.

Reading the built D1 machinery (`baseline_sections`, `agent_monitoring/baseline_sections.py`,
`upsert_baseline_section`, `ratify_baseline_section`, the `section_ratification` gate) turned up a
fact that shapes the decision: the table already has everything a vision section needs. It has no
`origin` column, but it already carries a free-text `produced_by` (used today as e.g.
`"baseline-deriver:change-impact+incident-learning"`), and `upsert_baseline_section` already refuses
to write `status='ratified'` from any path but the ratify-resolve one. A hand-authored section and an
agent-derived one can be the *same kind of row* without any schema change.

`cmd_open_dossier` (`agent_core/cli.py`) was also read: it hard-requires `args.repo_url`, clones it,
and runs `ProductUnderstandingAgent` unconditionally to (re)derive sections 01/03/12. This is the
"existing product" path ADR 0040 contrasts the vision section against, and it matters for how a
dossier interacts with a vision-authored section — see Decision 4.

## Decision

### 1. Storage: no new table, no new column

A vision section is a `baseline_sections` row, written through the existing
`POST /api/baseline/sections` → `upsert_baseline_section` path, indistinguishable in shape from a
derived section. What distinguishes it is the existing `produced_by` field, given a reserved prefix:
**`authored:<user-email>`**, set **server-side from the authenticated identity**, never trusted from
the request body. Concretely: `api_ingest_baseline_section` ignores any client-supplied
`body.produced_by` when `identity.auth_source == "cookie"` (a human, hosted-app session) and
overwrites it with `f"authored:{identity.email}"`; the existing PAT/`agent-cli` path
(`auth_source != "cookie"`) is unchanged and keeps trusting its own `produced_by`. `input_digest` is
never sent by the authoring UI — there is no deterministic input document behind hand-typed text, so
every explicit save is a real write, subject only to the existing byte-identical no-op collapse
`upsert_baseline_section` already performs (§2 of ADR 0047 — a resubmit of unchanged text bumps
nothing).

**Any of the twelve arc42 sections may be authored**, org's choice — unlike derived coverage
(ADR 0047 §4), authoring has no drafting-agent dependency to gate it. A missing row still reads as
"nothing here yet," exactly as ADR 0047 established.

**Prerequisite: a `repo_connection` must exist first.** `baseline_sections.repo_connection_id` is a
non-nullable foreign key and stays that way — a vision-only org type is not introduced. A greenfield
org runs ordinary onboarding against an empty or scaffold repository (the X1 path) to get a
`repo_connection_id`, then authors its vision section against that connection. `repo_connection_id`
remains the one anchor every downstream reader (dossier, staleness, D3) already assumes.

### 2. Ratification: the same `section_ratification` gate, authoring is never itself a signature

A vision section is written `status='observed'` on insert — same as a derived section, same
invariant (`upsert_baseline_section` never writes `ratified`). It becomes `ratified` only through the
existing `section_ratification` approval-resolve path, signed by the section's accountable persona
per `spec-ontology.md`'s Section ownership table (Product Manager for 01, Architect for 02/04, etc.),
using the persona-slot assignment and fallback machinery already built (S1/S3/S6, ADR 0038/0045).
This holds even in a one-person org where the same human wrote the text and signs it — the signature
stays an explicit, separate act, and no special case for solo founders is introduced; the existing
substitute-approver fallback already covers that org shape.

### 3. Transition to derivable: an ordinary version bump, not a new mechanism

When the product exists and a built agent can derive a section for real, the normal deriving path
(`ProductUnderstandingAgent` via `cmd_open_dossier`, or `BaselineDeriver`) writes to the **same row**
through `upsert_baseline_section`, exactly as it does for any re-derivation. If the derived text's
content hash differs from the stored authored text (expected, once real content exists),
`version` increments per the unchanged ADR 0047 §2 rule and `produced_by` flips from
`authored:<email>` to the deriving agent's label. Because this is a version moving past whatever
`ratified_against_version` a prior signature recorded, it is **exactly** the trigger D3's
`recompute_section_staleness` (ADR 0039, spec phase-d/12) already watches for. **No new code path.**
A signed vision section going stale the moment real derivation produces different text is correct
behavior — the same "surfaced, never enforced or auto-resolved" staleness every other section gets —
not a regression to suppress. This is the concrete meaning of the unit catalog's "created as observed
alongside it": operationally it is the same row's next version, not a second coexisting row (the
`UniqueConstraint("repo_connection_id", "arc42_section")` on `baseline_sections` forbids two rows for
one section, and reusing that constraint rather than relaxing it is deliberate — one row per section
per repo connection stays true for every section, vision or derived).

### 4. Dossier open: no separate code path

`cmd_open_dossier` is unchanged. A dossier opened once the repo has real content re-derives 01/03/12
through `ProductUnderstandingAgent` exactly as it does today, whether or not those sections were
previously vision-authored — this is Decision 3's transition firing through the existing entry
point, not a new one. Consistent with ADR 0040's "two entry points, one downstream model": nothing
about opening or working a dossier branches on whether the section it amends started as `authored:`
or as agent-derived.

## Rejected alternatives

- **A new `origin` column alongside `produced_by`.** Rejected — `produced_by` already carries
  provenance as free text; a second field encoding overlapping information is exactly the kind of
  duplicate object ADR 0040 rejected at the dossier grain, one level down at the column grain.
- **A separate `vision_sections` table, later merged into `baseline_sections`.** Rejected for the
  same reason, more sharply: it is two objects at the grain [ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
  explicitly closed to "one downstream model," plus an unspecified merge step this ADR would then
  have to invent.
- **Authoring counts as ratification.** Rejected — breaks the D1 invariant that `status='ratified'`
  is written only by the ratify-resolve path, and removes the one deliberate human-decision moment
  ADR 0035 exists to preserve, even where the author and the ratifier happen to be the same person.
- **Gate re-derivation until the repo has "real" content, to protect a freshly-signed vision section
  from day-one churn.** Rejected — it would add a semantic materiality threshold to a decision
  ADR 0047 §2 deliberately kept as a pure content-hash check, on the *drafting* side rather than the
  bump side, which does not make it less of a heuristic. If day-one churn on a scaffold repo proves
  to be a real nuisance, it is a UX/workflow fix (don't open a dossier against an empty scaffold) or
  a later, separately-decided unit — not a special branch in `cmd_open_dossier` today.
- **Relax `repo_connection_id` to nullable so a vision section can exist before any repo connects.**
  Rejected — forks the "one anchor" property every reader of `baseline_sections` already assumes,
  for the sake of skipping one onboarding step that already exists (connect an empty repo).

## Consequences

- **Unit D5 is buildable with no migration.** `baseline_sections`, `section_ratification`, and D3's
  staleness recompute are reused exactly as built; the only new code is the server-side `produced_by`
  stamping rule in `api_ingest_baseline_section`, a hosted-app authoring surface that calls the
  existing endpoint, and onboarding guidance for a greenfield (empty/scaffold repo) connection.
- **`produced_by` gains a reserved, load-bearing prefix.** Any future reader that branches on
  authored-vs-derived (a UI badge, a report) parses `produced_by.startswith("authored:")`; nothing
  else may repurpose that prefix.
- **A signed vision section can go stale the first time a dossier runs against real code.** This is
  intended and needs no suppression; D3's existing rendering (never auto-clearing, never blocking)
  already handles it.
- **[ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)'s
  named-but-open greenfield entry point is closed.**

## Amendment (2026-09-08) — the storage scoping is superseded by ADR 0092

[ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
(unit D8) re-keyed `baseline_sections` to the product — `UNIQUE(product_id, arc42_section)` — so this
ADR's `repo_connection_id` anchor and unique constraint describe the pre-D8 schema. The authored-row
mechanics (server-stamped `authored:<email>`, ratify via the existing gate, derived transition by
version bump) stand unchanged at product scope.
