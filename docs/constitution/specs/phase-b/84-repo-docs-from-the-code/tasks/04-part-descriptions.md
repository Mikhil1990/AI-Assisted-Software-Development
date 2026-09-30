# Task 04 — part descriptions come from folder pages; a person's edit stays

**Spec:** [phase-b/84](../spec-plan.md) · ADR 0233 §3, ADR 0159 §4 · VD14 · session B · no migration

## ⚠️ Before you start

- `tasks/03`'s criteria are verified.
- Level 1 (`agent_monitoring/level_1.py`) is **not** changed (ADR 0233 §3).
- No column is added to `product_blocks`. The "ours or a person's" test is the three-value comparison
  in VD14 — nothing else.
- §05 will redraft once and a signed §05 returns for re-signing (Review Note 1). That is intended. Do
  not skip the roster write to avoid it.
- No new tests (K7); no commit or push (K8).

## Steps

1. **Lookup.** In `agent_core/repo_docs.py`, `part_summary(conn, org_id, repo_connection_id, path) ->
   (summary, prior_summary) | None`: the folder page for `path`, else the nearest parent folder page
   with a non-empty summary, else `None`. `path` empty or `.` → `None` (a whole-repo part keeps
   `propose_block`, ADR 0159 §1).
2. **`propose_part_block`** (`product_import.py:112`) gains an optional `summary` argument; when given,
   `purpose = summary`, otherwise the template exactly as today.
3. **`sync_roster_from_parts`** (`product_import.py:139`): for each part, look up `part_summary` by the
   connection it already resolves; pass the summary to `propose_part_block`. Before overwriting an
   existing block, compare the stored `purpose` with `{template sentence for this part, summary,
   prior_summary}` — only a match may be overwritten; otherwise keep the stored `purpose` and write the
   other fields as today. The identity-conflict rule (`_block_conflict`) is unchanged.

## Evaluation Criteria

1. Scratch DB with personalAgent read (session B's run) and its parts answer: run `sync_roster_from_parts`; every part block whose path has a folder page has `purpose` equal to that page's `summary`; `SELECT count(*) FROM product_blocks WHERE purpose LIKE 'Realizes the %'` returns only whole-repo or page-less parts (paste the count and which).
2. Edit one block's `purpose` by hand ("Person wrote this"), rerun `sync_roster_from_parts`: the text is still "Person wrote this".
3. Rewrite that part's folder page with a new summary (a second pass), set another block's purpose to the old summary, rerun: that block now has the new summary (`prior_summary` matched).
4. `git diff --stat agent_monitoring/level_1.py agent_monitoring/migrations` shows no change.
5. A scratch `understand-product` run on the scratch DB redrafts §05 (its `version` goes up by one) and a second run with nothing changed leaves §05's `version` unchanged.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. Session B ends: show the owner §05's
parts on Product with their new descriptions (the scenario's "what each part of the code does").
