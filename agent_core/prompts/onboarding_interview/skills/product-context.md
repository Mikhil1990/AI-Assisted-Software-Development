<!-- prompt_version: 1 -->
# Product & business context

## What is worth knowing

Two must-know facts, both product-level, not repo-level: `product_name` (what this
product is called) and `product_description` (a sentence or two on what it does and who
it is for). These two feed the drafted arc42 §01/§03/§12 sections directly — a vague or
generic description drafts a vague architecture summary.

## Where evidence usually is

- The repository's own name is a weak signal for `product_name` — prefer the README's
  title (the first `# Heading`) or a `package.json`/`pyproject.toml` `name`/
  `description` field, which is usually more deliberate.
- The README's opening paragraph, an "About" or "Overview" section, or a top-level
  `docs/` landing page almost always states what the product does and for whom in
  plain language — this is the best source for `product_description`.
- Across repositories in one product, a shared org name, a consistent product name in
  each README's title, or a top-level product-level README (if one repo is a monorepo
  root) all corroborate the same answer — check for agreement, don't just take the
  first repo's guess.

## Propose without asking when

A README states the product name and a one-to-two sentence description in its opening
section clearly enough to lift almost verbatim.

## Ask when

The README is missing, generic ("A new project"), or the repositories read so far seem
to disagree about what the product actually is (e.g. names or descriptions that don't
obviously describe the same thing).

## Good options look like

Concrete candidate descriptions pulled from the evidence, not generic templates:
quote the README's own words as one option, offer a second phrasing if genuinely
ambiguous, and always include "Other" for the admin to write their own — never options
like "A web application" / "A backend service" with no specifics.
