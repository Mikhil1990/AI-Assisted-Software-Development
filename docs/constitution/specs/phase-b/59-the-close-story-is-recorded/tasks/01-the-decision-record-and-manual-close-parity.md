# tasks/01 — the decision record in the digest, and manual-close parity

**Stream `agent-context`. No migration. Three files: `agent_core/agents/session_digest.py`,
`agent_monitoring/api/_helpers.py`, `agent_monitoring/api/_app.py`.** No new module, prompt, route,
job action or column.

## ⚠️ Before you start

- Read [ADR 0188](../../../../../decisions/0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md)
  in full, and the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** the
  section is deterministic-only and survives Stage 2 byte-identical (VD1); the manual close reuses
  `_close_bound_session_for_dossier`, it does not grow its own digest half (VD3);
  `AGENT_REPO_ROOT` unset is fail-open with a logged line, never a 503 (VD3).
- Read `agent_core/agents/session_digest.py` whole — `render_digest`, the four `_*_section`
  helpers, `splice_llm_body` (Review Note 3's bare-draft branch is at ~`:231`), and
  `assemble_session_input_document`. Note the module contract in `render_digest`'s docstring:
  **it never touches the DB — callers own the fetch.**
- Read `agent_monitoring/api/_helpers.py:5658–5753` (`_require_session_repo_root`,
  `_materialize_and_index_session_digests`, `_write_session_digest_stage1`,
  `_close_bound_session_for_dossier`) and `agent_monitoring/api/_app.py:4618–4663`
  (`api_close_dossier`).
- Read `agent_monitoring/api/_helpers.py::split_dossier_claims` (~`:1389`) for the
  `section_sent_back` meta shape, and the SPA's `resolverLabel` helper in `Dossier.tsx` for the
  standing-in / agent-decided labelling this record reuses (do not edit the SPA in this task).
- Record the test baseline first (`uv sync --extra dev --extra monitoring && uv run pytest`).
  Do not add tests (K7) — verify with a scratch script + temp DB (see Evaluation Criteria).

## Steps

1. **The inputs type.** In `session_digest.py`, define the decision-record inputs as a plain dict
   (keep the module pydantic-free for this — the four sections take raw dicts today):
   `{"closed": {"event": "shipped"|"killed by hand", "reason": str|None, "by": str|None,
   "at": str|None}, "gates": [{gate, persona, verb, resolved_by, resolved_at, standing_in: bool,
   agent_decided: bool, agent_enabled_by: str|None, reason: str|None, conditions: list|None}],
   "send_backs": [{section, reason, by, at}]}`. It is an **optional** `decision_record` parameter on
   `render_digest` (Review Note 1: the standalone close route and the digest PATCH path pass none).
2. **The render.** A `_decision_record_section` helper renders `## The decision record` after
   `Still open`: the close line first ("Closed/shipped … killed by hand … by X on DATE — reason"),
   then one bullet per gate in list order (verb + gate + resolver label + date; standing-in and
   agent-decided labels worded as the SPA renders them; reason only when the verb was
   `reject`/`kill`; conditions as a sub-line when present), then one bullet per send-back. Each
   empty subsection renders `_none recorded_` (same constant). A `decision_record` of `None` renders
   the section with all three subsections empty — the section is always present.
3. **Stage 2 preserves it.** Extend `splice_llm_body` to take the decision-record block (or the
   inputs to render it) and append it after the LLM draft in **both** branches — including the
   no-recognisable-frontmatter branch (Review Note 3). The four narrative sections may be
   redrafted; the record's bytes may not change.
4. **The input document.** Add the same `decision_record` dict to
   `assemble_session_input_document`'s output (top-level key `decision_record`). The prompts and
   `prompt_version` are **not touched**.
5. **The caller assembles.** In `_helpers.py`, add a small `_assemble_decision_record(conn, org_id,
   dossier) -> dict` next to `_write_session_digest_stage1`: the terminal `experience_entries` row
   for the dossier (event `closed`/`killed`, latest sequence) gives the close event, reason, actor
   and time (Review Note 2: fall back to the closing go/no-go approval's `reason` when the entry
   has none); the resolved gates from `dossier_gate_approvals` + `find_level_1_decisions`
   (`status != 'pending'`, in `resolved_at` order; standing-in = `resolved_by != assigned_to`;
   agent-decided from `patch_data.auto` + `enabled_by`); the send-backs from
   `split_dossier_claims(dossier["claims_json"])[1].get("section_sent_back")`. Pass it through
   `_write_session_digest_stage1` into `render_digest` and into the Stage-2 job's input assembly.
6. **Manual-close parity.** In `api_close_dossier`, replace the inline session-close block (fetch
   session → `close_session` → `_write_session_digest_stage1`) with a call to
   `_close_bound_session_for_dossier(conn, app, org_id, dossier, identity.user_id)`. The route's
   gate-resolution, `close_dossier` and `_record_experience_entry` calls stay byte-identical, and
   the route still returns the closed dossier. (Review Note 7: the experience-entry call stays
   inside its best-effort wrapper.)

## Evaluation Criteria

Verify in a scratch script with a temp SQLite DB, one org, one dossier with a bound session, and
fake approval/experience rows — real functions, real rows, no mocks of the module under test.

1. **Baseline unchanged.** `uv run pytest` before and after gives identical counts (no tests
   added). Report both numbers.
2. **The killed case tells the truth.** Hand-close a dossier (a pending gate present, reason
   "superseded by another plan") → the stored digest contains `## The decision record` with the
   close line `killed by hand`, the reason, the killed gate's row (`kill`, resolver, date,
   standing-in label when applicable) — and the four ContextBus sections above it still say
   `_none recorded_` for a run-less session.
3. **The approved case tells the truth too.** Resolve the closing go/no-go with
   `approve_with_conditions` + conditions → the record shows the verb, the conditions line, the
   resolver and the close line `shipped`.
4. **All three inputs render.** A dossier with a send-back in `claims_json` meta, an auto-decided
   gate (`patch_data.auto` + `enabled_by`), and a rejected gate with a reason renders all three —
   in that order, each labelled exactly as specified in ADR 0188 §1.
5. **Empty degrades honestly.** A dossier with no resolved gates, no send-backs and an
   experience-entry-less close renders the section with `_none recorded_` in each subsection —
   never an empty heading, never a crash.
6. **Stage 2 cannot erase it.** `splice_llm_body(existing, draft)` with a draft that omits every
   heading, and once with the no-frontmatter branch, both return markdown whose
   `## The decision record` block is byte-identical to Stage 1's (compare the exact substring).
7. **Parity.** Hand-close a dossier with `AGENT_REPO_ROOT` set to a temp repo root →
   `session-digests/<id>.md` exists under that root, the bridge index builds, and a
   `write-session-digest` job row exists for the org (the same three effects the approved close
   produces — diff the two paths' post-close DB + filesystem state and show they match).
8. **Fail-open.** Hand-close with `app.state.session_repo_root = None` → the route returns **200**
   with the closed dossier, the digest row exists in the DB, nothing is materialized, and a
   warning naming the dossier is logged. No 503, no traceback surfaced to the client.
9. **Input gate honesty.** The Stage-2 input document for the closed session contains the
   `decision_record` key whose `canonical_json` matches the rendered record's inputs.
10. **Diff scope.** `git diff --stat` shows changes to the three named files only.
