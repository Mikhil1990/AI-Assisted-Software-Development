# Task 01 — the bundle gains four inputs

**Spec:** [phase-b/87](../spec-plan.md) · VD2 · contract row A1 · session A · no migration

## ⚠️ Before you start

- Read the spec's Start here, VD2, and Review Notes 1 and 6.
- The bundle is composed in `agent_monitoring/runtime_context.py::build_runtime_context`. Every key it
  returns today stays byte-for-byte the same. You only **add** keys.
- **Caps are not applied here.** The bundle returns full data, and `tasks/02`'s loader cuts it (VD5).
- The bundle still never includes the docs mirror, compiled skills, the **section** digest or
  `work_kind`.
- Every store function you call already exists on both backends. Add none.
- No new test (K7). No commit (K8).

## Steps

1. **Before any edit**, record the current bundle's keys. In a scratch script under the scratchpad
   (not the repo):
   - Seed a temp SQLite DB with one org, one repo connection with a repo profile, two repo-docs pages,
     and one dossier.
   - Give the dossier a brief, one answered `planning_question` approval, one learning, and one session
     with `digest_markdown`.
   - Call `GET /api/runtime/context?repo_connection_id=…&dossier_id=…` through FastAPI's `TestClient`.
   - Print `sorted(keys)` of the top level and of `dossier`. Save the output as `before.txt`.
2. In `build_runtime_context`, after `repo` is built, add top-level `repo_docs`:
   - `db.list_repo_docs_pages(conn, org_id, repo_connection_id)`, in its order.
   - For each row: `{page_key, title, version, content_hash, status, body_md}`, with `body_md` taken
     from `db.get_repo_docs_page(...)["body_md"]` (or `""`).
   - Add `["repo_docs_page", page_key, version]` to `version_items`.
3. Inside the `if dossier_id is not None:` block, add three keys to `result["dossier"]`:
   - **`session_digests`:** `db.get_session_by_dossier_id(conn, org_id, dossier_id)`. When it is not
     `None` and has a non-null `digest_markdown`, `[{session_id, digest_markdown, reviewed_at,
     expires_at}]`; else `[]`. Version item: `["session_digest", session_id, reviewed_at or
     "sha256:"+sha256(digest_markdown)]`.
   - **`intake_answers`:** every row of `db.find_planning_question_approvals(conn, org_id,
     dossier_id=dossier_id)` that passes this filter, sorted by `created_at`:
     - status in `("approved", "rejected")`;
     - `decision != "kill"`;
     - the `patch_data` payload has `answers`;
     - it has no `resolved_via`.

     This is the same filter as `_helpers._maybe_resume_planning` (`:6309-6316`). Each row is
     `{approval_id, persona, stage, questions, answers, resolved_at}`. Version item:
     `["intake_answer", approval_id, resolved_at]`.
   - **`dossier_learnings`:** `db.list_dossier_learnings(conn, org_id, dossier_id)`, in its own order
     (newest first). Each row is `{event, origin_kind, origin_type, origin_id, author_persona,
     author_user_id, created_at, text}`. Version item: `["learning", origin_id or created_at,
     created_at]`.
4. Update the docstring of `build_runtime_context`, the module docstring, and the route doc at
   `agent_monitoring/api/_app.py:1752-1755`:
   - name the four new keys;
   - keep the exclusion sentence, with "digest" now written "the **section** digest";
   - cite ADR 0238.
5. Re-run step 1's script and save the output as `after.txt`.

## Evaluation Criteria

1. **(A1)** Run the step 1 script before and after the edit:
   - every line of `before.txt` appears in `after.txt` (old keys ⊆ new keys);
   - `after.txt` adds exactly `repo_docs` at top level, and `session_digests`, `intake_answers` and
     `dossier_learnings` under `dossier`;
   - `grep -E "work_kind|doc_mirror|compiled|section_digest"` over the printed JSON of the response
     returns nothing.

   Paste both key lists into the implementation log.
2. With the same seeded data:
   - `repo_docs` has 2 entries with non-empty `body_md`;
   - `session_digests` has 1;
   - `intake_answers` has 1, whose `answers` equals the seeded answer;
   - `dossier_learnings` has 1.

   Printed by the script.
3. With a second call on a dossier whose session has no digest, and a connection with no repo-docs
   pages, `repo_docs == []` and `session_digests == []`. No error.
4. Two calls in a row over unchanged data return the same `context_version`. After adding one learning,
   the `context_version` differs.
5. `git diff --stat` shows only `agent_monitoring/runtime_context.py` and `agent_monitoring/api/_app.py`
   changed by this task.
