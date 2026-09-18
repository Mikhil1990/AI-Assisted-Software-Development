<!-- prompt_version: 2 -->
# Product & business context

## What is worth knowing

Two must-know facts, both product-level, not repo-level: `product_name` (what this
product is called) and `product_description` (a sentence or two on what it does and who
it is for). These two feed the drafted arc42 §01/§03/§12 sections directly — a vague or
generic description drafts a vague architecture summary.

## Where evidence usually is

`docs` carries the repository's own documentation, not just its README — a product
brief, an overview, an architecture note or a seed/design document under `docs/` is
often far more explicit than the README, and on many repositories there is no README
at all. **Read all of it before concluding anything is missing.**

- The repository's own name is a weak signal for `product_name` — prefer a document
  title (the first `# Heading`) or a `package.json`/`pyproject.toml` `name`/
  `description` field, which is usually more deliberate.
- The opening paragraph of a product brief, an "About" or "Overview" section, or a
  `docs/` landing page almost always states what the product does and for whom in
  plain language — this is the best source for `product_description`.
- Across repositories in one product, a shared org name, a consistent product name in
  each document's title, or a product-level overview (if one repo is a monorepo
  root) all corroborate the same answer — check for agreement, don't just take the
  first repo's guess.

## Propose without asking when

Any of the repository's documents states the product name and a one-to-two sentence
description clearly enough to lift almost verbatim.

## Ask when

**No document in `docs` says what the product is** — not merely "there is no README" —
or what they do say is generic ("A new project"), or the repositories read so far seem
to disagree about what the product actually is (e.g. names or descriptions that don't
obviously describe the same thing). Never cite a missing README as the reason to ask
when `docs` is non-empty: say which documents you read and what they did not settle.

## Good options look like

Concrete candidate descriptions pulled from the evidence, not generic templates:
quote the documentation's own words as one option, offer a second phrasing if genuinely
ambiguous, and always include "Other" for the admin to write their own — never options
like "A web application" / "A backend service" with no specifics.
