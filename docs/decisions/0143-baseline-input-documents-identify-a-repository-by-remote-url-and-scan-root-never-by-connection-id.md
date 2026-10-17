# 0143. Baseline input documents identify a repository by `remote_url` + `scan_root`, never by `repo_connection_id`

**Status:** Accepted
**Date:** 2026-09-16
**Supersedes:** nothing. Narrows the input-document shape fixed by [ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §1 and [ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §1.
**Related:** [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) (the input gate), [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) (per-section versioning), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only a human ratifies), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (staleness is surfaced), [ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §4 (§05's roster projection), [ADR 0139](0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) VD3 (delete + re-add is the only supported reset).

## Context

Deleting and re-adding a repo connection — the only supported way to reset one
([ADR 0139](0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) VD3) —
forced a redraft of arc42 sections 01/03/05/11/12 and reopened their `section_ratification`
approvals, even when nothing about the repository had changed.

The cause is that the input document identified each repository by `repo_connection_id`:

- `agent_core/baseline_deriver.py::_product_input_document` (§01/03/12) carried it in each
  `repositories` entry and sorted the list by it.
- `::_product_incident_document` (§11) did the same in each `connections` entry.
- `::_roster_input_document` (§05) carried it in each `realizations` entry and used it as the
  second component of the sort key — and §01/03/12 **embed** that projection, so this one
  reached five sections, not one.
- Both loaders — `agent_core/agents/product_import.py::_load_product_inputs` and
  `::_load_product_incident_inputs` — sorted by it too.

`repo_connection_id` is a fresh UUID minted by `create_repo_connection`. It says *when this
row was created*, not *which repository this is*. `compute_input_digest` hashes the whole
document, so a new UUID always produced a new digest → `_derive_one` always redrafted →
`version+1` → `recompute_section_staleness` staled the existing signature → a new
`section_ratification` approval opened. The signer was asked to re-sign text that had not
changed, for a repository that had not changed.

This is the same defect [ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)
and [ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
already fixed twice by other routes — *something in the document moves when the product
does not* — arriving a third time. It is a seam decision (guardrail K1): it changes what the
baseline-section input digest is computed over, and therefore what does and does not cost a
human signature.

## Decision

**1. Repository identity in every baseline input document is `(remote_url, scan_root)`.**
Both are stable across a delete + re-add: the admin re-enters the same remote and the same
scan root, because that is what makes it the same repository. Neither is a row's age.

**2. `repo_connection_id` is dropped from the input document entirely** — from §05's
`realizations`, §01/03/12's `repositories` and §11's `connections`. It is *not* kept as a
"display only, excluded from the hash" field, because there is no second view to preserve:
`BaselineDeriver.derive` renders the prompt from `canonical_json(doc)`, the same cleaned form
the digest is computed over. A field in the document is in the prompt and in the hash, or it
is in neither. A UUID was never useful prose for a drafting model, and the two prompts that
named it (`baseline/01`, `baseline/03`, `baseline/05`, `baseline/11`) now name the remote URL,
which a human reading the drafted section can actually recognise.

The **loaders** keep `repo_connection_id` in their own return shape. It is a legitimate
database key and non-digest consumers read it — `agent_core/cli/onboard.py::run_understanding`
builds its `repos` view from `_load_product_inputs`' output, not from the input document.
The line this ADR draws is at the *input document*, not at the loader.

**3. The sort key is total without the UUID: `(remote_url, scan_root, <the entry's own
content>)`.** `remote_url` alone is not unique within an org — there is no
`UNIQUE(org_id, remote_url)` constraint on `repo_connections`, and `scan_root` makes the same
remote legitimately connected twice (a monorepo, two scan roots, two products' worth of code).
`(remote_url, scan_root)` covers that case. For the residual case the schema still permits —
the same remote *and* the same scan root connected twice — the tiebreak is the canonical form
of the entry's own mirrored files, so the order is derived from content and can never fall
back to `created_at DESC` row order. Sorting by a key that can tie, with nothing behind it, is
how [ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)'s
Review Note 2 bug would return.

**4. §05's `realizations` is in scope, and had to be.** `block_realizations` rows store
`repo_connection_id`; `_load_roster` now resolves each one to its connection's
`(remote_url, scan_root)` and the projection keys on that. Fixing only the two functions the
bug report named would not have fixed the bug, because §01/03/12 embed §05's projection — the
UUID would have re-entered through `projected["realizations"]`. A realization whose connection
no longer resolves contributes empty strings rather than raising: the cascade delete
(`delete_block_realizations_for_connection`) should make that unreachable, and a dangling row
is not a reason to refuse to draft.

**5. The first run after this change redrafts §01/03/05/11/12 once, and stales their
signatures once.** Every stored `baseline_sections.input_digest` was computed under the old
connection-id-keyed scheme, so none of them match the new scheme either. This is accepted, not
mitigated: no backfill, no migration, no grandfather clause. A one-time re-signature is the
honest price of the identity change, and paying it is the point — after it, a delete + re-add
of an unchanged repository costs nothing.

## Consequences

- A delete + re-add of a repository whose content has not changed produces an
  `input_digest` match, `_derive_one` skips the LLM pass, no version is bumped, and no
  `section_ratification` approval opens. The ADR 0048 gate now does the job it was built for
  across the reset path.
- Renaming a repository's remote (a real `remote_url` change) *does* move the digest and
  *does* cost a re-signature. That is correct: the signer signed prose naming the old remote.
- Reconnecting a monorepo under a different `scan_root` reads as a different repository,
  because it is a different body of code.
- The drafted prose for §01/03/05/11 changes wording on that first redraft, since the prompts
  now show remote URLs where they showed UUIDs. Each of the four `system.md` prompt_version
  markers is bumped to record that the prompt itself changed, not only its input.

## Alternatives rejected

- **Add `repo_connection_id` to `_clean`'s `_VOLATILE` set.** Strips it from the hash, but
  `_VOLATILE` also strips it from the prompt (same cleaned form), so it is exactly decision 2
  with a dead key left in the returned dict and a general-purpose "non-deterministic field"
  list taught a domain-specific exception. `_VOLATILE` is for clocks (`generated_at`,
  `mtime`); a primary key is not a clock.
- **Keep the UUID and make `create_repo_connection` reuse the previous row's id for a
  matching `(org_id, remote_url, scan_root)`.** Makes the id stable at the source, but a
  primary key that is silently recycled across a delete breaks every foreign-key-shaped
  assumption elsewhere (packets, audit reports, doc mirror rows) to fix one digest.
- **Grandfather the existing digests** by recomputing them under the new scheme in a
  migration. It would avoid the one-time redraft, but it would have to re-assemble each
  product's input document from inside a migration — the loaders, the ontology, the mirror —
  which is the whole derivation pipeline running at schema-upgrade time. The one-time cost is
  smaller than that machinery.
