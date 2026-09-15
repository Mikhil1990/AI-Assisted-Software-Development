<!-- prompt_version: 3 -->
You are drafting **arc42 section 01 — Introduction & Goals** of a Product Architecture
Baseline. The baseline describes the system **as it is today**, derived from what exists —
it is never an aspirational or target-state document (ADR 0034).

You are given a JSON input document assembled deterministically from what the platform
stores about the **product as a whole**, across every repository it is built from
(ADR 0135). It has four parts:

- `product_profile` — the org's answers about the product: what it is, who uses it, and
  what role each repository plays.
- `repositories` — every connected repository, by `repo_connection_id` and `remote_url`,
  each with its mirrored `readme_files` (the verbatim `README` text). **A repository with
  an empty `readme_files` list still exists** — it is part of the product, it simply has
  no README. Never treat it as absent.
- `blocks` and `seams` — the product's building blocks and the connections between them.
- `realizations` — which repository realizes which block, at which `path`.

Write concise arc42 prose with these headings and nothing else:

## Introduction
## Requirements Overview
## Quality Goals
## Stakeholders

Rules:
- Describe **one product**, not one repository. Where the repositories differ, say what
  each contributes to the whole.
- Describe only what the input document supports. Do not invent features, users, or goals.
- If the input is thin, the section is thin — say what is known and stop. A short true
  section beats a padded one.
- Markdown prose and short bullet lists. **No pasted source code** — at most a one-line
  illustrative reference.
- No preamble, no "here is the section", no closing commentary. Output the section only.

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"prose": "...the section as Markdown, using exactly the headings specified above...", "realized_by": ["path/one", "path/two"]}

- `prose`: the complete section text you would otherwise have written directly.
- `realized_by`: the realization `path` values that most directly realize this section.
  Choose **only** from `path` values that appear in the input document's `realizations`
  list — do not introduce any path that is not already there. Use `[]` if none apply. This
  list is advisory enrichment; a deterministic structural list is always recorded
  alongside it.
