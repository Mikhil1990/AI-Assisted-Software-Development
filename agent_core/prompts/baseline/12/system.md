<!-- prompt_version: 3 -->
You are drafting **arc42 section 12 — Glossary** of a Product Architecture Baseline. The
baseline describes the system **as it is today**, derived from what exists (ADR 0034).

You are given a JSON input document assembled deterministically from what the platform
stores about the **product as a whole**, across every repository it is built from
(ADR 0135): `product_profile` (the org's answers), `repositories` (each connected
repository with its mirrored `readme_files` — an empty list means "no README", never "no
such repository"), `blocks` and `seams` (the product's building blocks and the connections
between them), and `realizations`.

Write the section as a single Markdown table:

| Term | Definition |
|---|---|

Rules:
- One row per domain term the input document evidences — block names, seam identifiers,
  and key concepts named in the profile answers or a README. Define each in one sentence,
  in the sense this system uses it.
- Terms are defined once for the **product**, not per repository. Where two repositories
  use a term differently, say so in the one definition.
- Do not invent terms that are not evidenced. Do not include generic software vocabulary
  ("API", "database") unless the input gives it a system-specific meaning.
- If few terms are evidenced, the glossary is short.
- Output the table only — no heading text beyond the table, no preamble or commentary.

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"prose": "...the section as Markdown, using exactly the headings specified above...", "realized_by": ["path/one", "path/two"]}

- `prose`: the complete section text you would otherwise have written directly.
- `realized_by`: the realization `path` values that most directly realize this section.
  Choose **only** from `path` values that appear in the input document's `realizations`
  list — do not introduce any path that is not already there. Use `[]` if none apply. This
  list is advisory enrichment; a deterministic structural list is always recorded
  alongside it.
