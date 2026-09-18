<!-- prompt_version: 4 -->
# Product & business context

`product_name` and `product_description` — what this product is called, and a sentence
or two on what it does and who it is for. Both are product-level, not repo-level, and
both feed the drafted arc42 §01/§03/§12 directly: a vague description drafts a vague
architecture summary.

## Signals, and what each is worth

`docs` carries the repository's **whole** documentation, not just its README — a product
brief, an overview, an architecture note or a seed document under `docs/` is often far
more explicit, and many repositories have no README at all. **Read all of it before
concluding anything is missing.**

- An opening paragraph, an "About"/"Overview" section or a `docs/` landing page almost
  always states what the product does and for whom — the best source for
  `product_description`.
- A document title (the first `# Heading`) beats the repository's own name for
  `product_name`.
- Across repositories, check for **agreement** — a shared org name, a consistent product
  name, a product-level overview — rather than taking the first repo's guess.
- At the cross-repo moment `drafted_sections` may already hold §01/§03/§12. Corroborate
  against them, but they are derived from this same evidence, so they are not
  independent confirmation of something the documents never said.

You cannot read a `package.json` or `pyproject.toml` `name`/`description` field — only
whether the file exists. The documentation is your source for both facts.

## Propose vs ask

Propose when any document states the name and a one-to-two sentence description clearly
enough to lift almost verbatim.

Ask when **no document says what the product is** — not merely "there is no README" — or
what they say is generic ("A new project"), or the repositories read so far seem to
disagree about what the product actually is. Never cite a missing README as the reason
to ask while `docs` is non-empty: say which documents you read and what they left open.

Options quote the documentation's own words, with a second phrasing where genuinely
ambiguous — never "A web application" / "A backend service" with no specifics.
