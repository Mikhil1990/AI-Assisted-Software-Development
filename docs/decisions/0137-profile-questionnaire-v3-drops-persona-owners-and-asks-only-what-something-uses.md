# 0137. Profile questionnaire v3 drops `persona_owners` and requires only what something uses

**Status:** Superseded by [0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md) — its v3 (v2 minus `persona_owners`) was never built; 0140 defines a smaller v3. **§4 (drafting reads only answers in the profile's own version) and §5 (persona owners come only from slot assignments) survive** into 0140.
**Date:** 2026-09-16
**Builds on:** [ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
(one product profile per org), [ADR 0095](0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md) §4
(new profiles pin a questionnaire version), [ADR 0134](0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md) §4
(the precedent of moving every stored profile to the next version in place),
[ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §1
(profile answers are an input to drafting §01/§03/§12).
**Upholds:** [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) /
[ADR 0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(persona slots are admin-assigned in the product).

## Context

The 2026-09-16 Product tab review (`docs/status/frontend-ux.md`, that date) flagged five required
questions in `agent_core/ontology/product_ontology.v2.json` as having no consumer. Checking the
code in the decision session changed the picture:

- **Every answer is now read.** Since G4 (ADR 0135), `product_import.py` passes the whole answer
  map, keyed by `field_key`, into `baseline_deriver._product_input_document` as `product_profile`,
  and that is the input for drafting sections 01, 03 and 12. No code reads any of the five *by key*,
  and their `consumed_by` labels (`"none (v1)"`, or `"org_personas"` for `persona_owners`) are stale.
- **`persona_owners` is harmful, not just unused.** It asks people to type who owns each persona.
  ADR 0037/0050 made persona slots an admin assignment in the product, so this free text can
  disagree with the real assignment. Because it goes into drafting, a stale or wrong owner list
  can end up in a drafted, signed architecture section.
- **`product_name` and `product_description`** are the most direct input §01 (Introduction & Goals)
  has, so they have a real use.
- **`primary_branch` and `environment_names`** feed nothing specific. Today they only make
  completeness and sign-off wait on answers nothing depends on.

## Decision

**A questionnaire v3 removes `persona_owners`, makes `primary_branch` and `environment_names`
optional, keeps `product_name` and `product_description` required, and every stored profile
moves to v3.**

1. **v3 is v2 minus `persona_owners`.** `primary_branch` and `environment_names` become
   `required: false`. Every other field is unchanged, including its key, type and question text.
   v2 is not edited in place, because stored profiles pin `ontology_version`.
2. **`consumed_by` tells the truth.** `product_name` and `product_description` say they feed
   baseline drafting for §01/§03/§12 (ADR 0135). The two optional fields keep `"none"` until a
   consumer exists. A field becomes required again only when a named consumer needs it, and that
   takes a new version.
3. **Every profile moves to v3 in place**, by a data migration with no DDL, following the 0053
   (v1→v2) precedent. Every v3 key already exists in v2, so answers and recorded ratification
   versions stay valid. `CURRENT_ONTOLOGY_VERSION` becomes 3.
4. **Drafting reads only answers to questions in the profile's own version.** Stored
   `persona_owners` answer rows are left in the database, but they are no longer passed to
   `_product_input_document`. This filter is the root-cause fix: any question a later version
   drops stops reaching drafting the same way, with no special case per key.
5. **Persona owners come from the admin's slot assignments only** (ADR 0037/0050). The profile
   never asks for them again.

**Rejected:**
- *Keep `persona_owners` but make it optional.* Its text would still reach drafting and could
  still contradict the admin's assignment.
- *Replace it with a read-only view of assignments on the Product page.* That is new UI with no
  asked-for need. Assignments are already visible where they are made.
- *Keep all four required and only fix the labels.* People would keep answering two questions
  nothing uses before a category can be signed.
- *Make all four optional.* §01 drafting loses its two most direct inputs whenever they are skipped.

## Consequences

- Completeness for `team_roles_and_personas`, `repositories_and_access` and `environments` gets
  easier to finish. A category that is newly complete opens its sign-off gate on the next answer,
  the same rule as the v2 move (phase-b/40 VD9). No gate is re-opened by the migration.
- A signed §01/§03/§12 whose input changes because `persona_owners` is filtered out goes stale
  through the normal input-digest path (ADR 0048/0047). That is correct: the old draft was fed
  text this decision rules out.
- Build work (not done in this session): `product_ontology.v3.json`, the migration,
  `CURRENT_ONTOLOGY_VERSION = 3`, and the version filter in `product_import.py`'s answer loading.
  Tests that pin `product_name` as a required field are unaffected. Queued in
  `docs/status/backlog.md`.
- Deferred: a "why we ask this" line per question sourced from `consumed_by` (review §5.14's other
  option) belongs to the P1 copy pass, not here.
