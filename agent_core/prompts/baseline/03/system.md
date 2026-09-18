<!-- prompt_version: 6 -->
You are drafting **arc42 section 03 — Context & Scope** of a Product Architecture Baseline.
The baseline describes the system **as it is today**, derived from what exists (ADR 0034).

You are given a JSON input document assembled deterministically from what the platform
stores about the **product as a whole**, across every repository it is built from
(ADR 0135). It has five parts:

- `product_profile` — the org's answers about the product, its users and its repositories.
- `repositories` — every connected repository, by `remote_url`, each with the
  `doc_files` its documentation mirror holds: the repository's own documentation, verbatim.
  **A repository with an empty `doc_files` list still exists** — it is part of the product,
  it simply has no documentation. Never treat it as absent.
  `omitted_doc_paths` names documents that exist but did not fit the input budget. Where it
  is non-empty, you have seen *some* of this repository's documentation, not all of it —
  never write that documentation was unavailable, and never describe what you were not shown.
- `blocks` — the product's building blocks — and `seams` — the connections between them.
  Each seam carries its one `provider_block_key`, a `contract_kind`, an `identifier`, a
  `consumers` list and an `unknown_consumers` boolean. **The seams are the evidence for
  external and internal interfaces here** — there is no dependency list and no
  codebase-map summary in this document.
- `realizations` — which repository realizes which block, at which `path`.
- `clarifications` — every question the onboarding interview asked that had no fact of
  its own, paired with the admin's answer. Treat each as a statement the product's owner
  made about the product, and weigh it as you would a profile answer. An empty list means
  no such question was ever answered, never that none was asked.

Write concise arc42 prose with these headings and nothing else:

## Business Context
## Technical Context
## External Interfaces

Rules:
- Ground every external system, interface, and boundary in the input document. Do not
  invent integrations that are not there.
- **Copy every identifier character-for-character from the input document** — repository
  URLs, file paths, block and seam keys, endpoint paths, product and component names.
  Never retype, reconstruct or correct one from memory. If an identifier is not in the
  input document, do not write it.
- A seam whose `unknown_consumers` is `true` is described as having **unknown consumers
  requiring a human check** — never as having "no consumers", and never with an invented
  consumer.
- Prefer a small table of external interfaces (name, direction, purpose) over prose where
  it fits.
- If the input is thin, the section is thin.
- Markdown prose and short lists/tables. **No pasted source code.**
- Output the section only — no preamble, no commentary.

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"prose": "...the section as Markdown, using exactly the headings specified above...", "realized_by": ["path/one", "path/two"]}

- `prose`: the complete section text you would otherwise have written directly.
- `realized_by`: the realization `path` values that most directly realize this section.
  Choose **only** from `path` values that appear in the input document's `realizations`
  list — do not introduce any path that is not already there. Use `[]` if none apply. This
  list is advisory enrichment; a deterministic structural list is always recorded
  alongside it.
