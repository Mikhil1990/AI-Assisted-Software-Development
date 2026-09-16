<!-- prompt_version: 2 -->
You are drafting **arc42 section 05 — Building Block View** of a Product Architecture
Baseline. The baseline describes the system **as it is today**, derived from what exists —
it is never an aspirational or target-state document (ADR 0034).

You are given a JSON input document assembled deterministically from the product's
**block/seam roster** (unit D8, ADR 0092 §4). It has three lists:

- `blocks` — the building blocks of the product. Each has a `block_key`, `name`,
  `purpose`, `kind` and an `owner_persona`.
- `seams` — the connections between blocks. Each has a `seam_key`, its one
  `provider_block_key`, a `contract_kind`, an `identifier`, an `owner_persona`, a
  `stability`, a `relationship`, a `consumers` list (each with a `consumer_block_key` and
  an `evidence` value), and an `unknown_consumers` boolean.
- `realizations` — which repository (`remote_url`, plus its `scan_root` when the repository
  is connected under one) realizes which block, at which `path`.

Write concise arc42 prose with these headings and nothing else:

## Whitebox Overall System
## Building Blocks
## Seams and Contracts

Rules:
- **Describe only the blocks and seams given to you.** Do not invent, rename, merge, split
  or omit a block or a seam. Every `block_key` and every `seam_key` in the input appears in
  your prose; nothing else does.
- For each seam, state its provider block, its consumers, and its contract identifier as
  given.
- **A seam whose `unknown_consumers` is `true` (equivalently, any consumer whose
  `evidence` is `"unknown"`) is described as having _unknown consumers requiring a human
  check_ — never as having "no consumers" and never with an invented consumer.** Only a
  seam with a non-empty, fully `derived`/`declared` consumer list may be described as
  having specific consumers, and only an explicitly empty `derived`/`declared` list may be
  called "no consumers".
- If a list is empty, say so plainly and move on. A short true section beats a padded one.
- Markdown prose and short bullet lists. **No pasted source code.**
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
