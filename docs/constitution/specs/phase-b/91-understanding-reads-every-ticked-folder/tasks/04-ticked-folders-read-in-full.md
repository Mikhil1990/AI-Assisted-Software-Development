# Task 04 — Ticked folders are read in full, after the skip check

**Spec:** [phase-b/91](../spec-plan.md) · VD4, VD12 · contract rows A6–A7 · session B · no migration

## ⚠️ Before you start

- Confirm `tasks/03` is logged verified.
- Read VD4 (all eight points), VD12, spec 84 VD9/VD10/VD11/VD12, spec 86 VD6/VD8, and Review Notes 1, 3, 4, 10,
  11, 12.
- **Default is READ.** Every failure path of the skip check reads every offered file. Verify with a stub, not only
  a real model.
- **Split, never cut, never raise the caps for ticked folders as a shortcut** (Review Note 10). Unticked folders
  keep spec 84 VD9's limits exactly.
- The ticked set comes from the parts answer (`product_import._repositories_answer`, `:384`) for this connection's
  `remote_url`. VD5's fold is `tasks/05`'s; here an inner ticked path is simply under an outer one.
- No new test (K7). No commit (K8).

## Steps

1. New prompt `agent_core/prompts/repo_docs/skip_check.md` (VD4.3 input/output, the "clearly useless only"
   instruction).
2. `agent_core/repo_docs.py`: compute the ticked paths; list files under them with sizes (VD4.2); load stored skip
   and read marks (VD4.4); offer only new/changed files to the skip check, in batches of ≤ 400; apply VD4.3's
   acceptance rule and failure rule.
3. Folder pages for every folder under a ticked path that directly holds a file (VD4.1); pack files into calls of
   ≤ 60,000 characters, slicing larger files (VD4.5); one summary call when a folder needs more than one call.
4. Page lines `- Skipped: <path> — <reason>` with a `file` link carrying `blob_sha`; "not read: over 1 MiB" lines.
5. `only_pages` / stale rewrites follow the same rules and pass unrelated skip marks through (VD4.7).
6. `onboarding_state.steps.repo_docs.read_rules = 2` and `ticked_paths` on a full write; `agent_core/cli/onboard.py::_reread_repos_needing_docs`
   full-writes a connection with `read_rules` absent/< 2 or changed `ticked_paths` (VD4.8).
7. Reconcile hook-named docs (spec 84's own text is amended in `tasks/07`); append the implementation-log entry.

## Evaluation Criteria

1. **(A6)** Scratch first-read of `../personalAgent` with the owner's parts labels (android, backend, android/app,
   deploy, docs):
   - a `folders/<p>` page exists for every folder under those paths that directly holds a non-never-open file
     (expected 22 from the local checkout; print the list and the count);
   - `backend/uv.lock` appears on `folders/backend` as `Skipped: … — <reason>` (real model) — or, with a stub,
     whatever the stub skipped, each with its reason;
   - `deploy/f14-cloud-run.sh` (9,471 chars) is sent whole: the logged call inputs contain all of it;
   - no logged call input exceeds 60,000 characters (print the max).
2. **(A6)** Every file under the ticked paths is either linked on a page as read, listed as skipped with a reason,
   or listed as "not read: over 1 MiB" — a scratch script diffing the listing against the page links prints
   `missing: 0`.
3. **(A7)** Skip-check stub returning (a) `""`, (b) `"not json"`, (c) raising `LLMEmptyContentError`, (d) a skip for
   a path not offered: each run gives 0 skips (0 in (d) for the unoffered path) and the job output names the
   failure for (a)–(c).
4. **(A7)** Second full write with no file changes: the skip check is offered 0 files, and the set of skip lines
   and every ticked page's skip/read marks are identical (print both sets and `==`).
5. An unticked top-level folder still gets spec 84 VD9's treatment (≤ 12 files, 8,000-char slices) — show one.
6. `_reread_repos_needing_docs` on a scratch DB returns personalAgent for a full write when `read_rules` is absent,
   and does not when it is `2` with the same `ticked_paths`.
7. A body copying a ≥ 60-char source line still raises `UnstorableText`; at session end
   `uv run pytest tests/test_repo_docs_storable.py -q` → all passed.
