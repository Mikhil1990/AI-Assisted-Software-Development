# tasks/03 — the ledger rides planning and the build

**Stream `agent-context`. No migration. Three files: `agent_monitoring/api/_helpers.py`,
`agent_core/cli/plan_build.py`, `agent_monitoring/packet_types.py`.** No new route, no new job
action, no packet type, no admission change, no SPA change.

## ⚠️ Before you start

**Session B — starts only after session A (tasks/01+02) is complete and its criteria verified.**
Read ADR 0189 §3b/§3c in full, and the spec's §Verified Decisions and §Review Notes. **Closed, not
choices:** the flag composes at replay time and is absent when the ledger is empty (VD4); the
packet extension is payload-only — no seventh packet type (VD5, Review Notes 1/4); the ledger
references, it never re-records D16's answers (Review Note 5); a learning never blocks, waits or
orders anything (Review Note 2).

- Read `_maybe_resume_planning` (`_helpers.py:4823`) whole — the `--clarifying-answers`
  composition, the stashed-argv-verbatim rule, the `_argv_value` connection check, and the
  sibling-answers join (ADR 0177 §3). The learnings file composes in the same helper, by the same
  rules; the two files never merge.
- Read `cmd_plan` (`agent_core/cli/plan_build.py:126` context, `:270` the `--clarifying-answers`
  read into `context.metadata`) — `--dossier-learnings` mirrors it exactly.
- Read `packet_types.py`'s registry and its frozen-six contract, then `feature_spec`'s entry — the
  widening is `optional_fields` only. Read where planning (re)drafts the `feature_spec` packet
  (`create_packet` callers in the replay/regeneration paths) to find the one composition point.
- Read `require_admitted_packet` / `cmd_build`'s packet read just enough to confirm **no admission
  change is needed** — the array rides the signed payload like any other field. If you find
  yourself editing `packet_admission.py`, you have crossed the boundary; stop.
- Record the test baseline first (`uv sync --extra dev --extra monitoring && uv run pytest`).
  Do not add tests (K7) — verify with a scratch script + temp DB (see Evaluation Criteria).

## Steps

1. **The composition helper.** In `_helpers.py`, next to the `--clarifying-answers` composition:
   a small `_compose_dossier_learnings_file(conn, org_id, dossier_id) -> Optional[str]` —
   `db.list_dossier_learnings` (oldest first for narrative order), rendered to one markdown file
   in a temp dir (event-labelled lines, the `origin` and author named in data — **ids in
   structured front-matter per entry, never embedded in the prose lines**, Review Note 5).
   Zero entries → `None`, no file written.
2. **The argv threading.** In `_maybe_resume_planning` (and any other enqueue site that resumes
   planning on a dossier — the recycle regeneration job, a re-cut's replay): when the helper
   returns a path, append `--dossier-learnings <path>` to the stashed replay argv, used verbatim
   otherwise — never reconstructed (the helper's own recorded rule). When it returns `None`, the
   argv is byte-identical to today's. In-flight requests' stored argv predates the flag and is
   never migrated (VD4).
3. **`cmd_plan` reads it.** `--dossier-learnings` (optional): read the file into
   `context.metadata["dossier_learnings"]`, exactly the `--clarifying-answers` pattern at
   `:270`. No LLM call, no prompt change, no `prompt_version` bump — the context text is the
   ledger's own words.
4. **The packet payload.** Widen `feature_spec`'s `optional_fields` in `packet_types.py` with
   `dossier_learnings` (one line — the declared shape; nothing else in the registry moves). At
   the packet (re)draft composition point, planning writes the array:
   `[{event, text, origin_type, origin_id, author_persona, created_at}]` from
   `list_dossier_learnings`, each `origin_id` the structured reference (VD2). Zero entries → the
   key is **absent** from the payload, never `null` or `[]` (Review Note 6). The packet is
   otherwise drafted, signed and admitted exactly as today.
5. **Build consumes it unchanged.** Verify — with a scratch run, not by editing — that
   `cmd_build`'s existing `feature_spec` packet read delivers the array into the build's context
   (the payload rides admission like any other field). If the build's context composition drops
   unknown payload keys, add the one read that surfaces the array in the build's input document —
   no admission logic, no gate, no failure branch.
6. **Nothing else.** No seventh type, no admission edit, no digest change, no SPA edit. `git diff
   --stat` shows the three named files only.

## Evaluation Criteria

Verify with a scratch script against a temp SQLite DB and a real enqueue through
`_maybe_resume_planning` (real stashed argv from a seeded `planning_question`), plus a real
`cmd_plan` invocation in a sandboxed scratch repo; delete the scratch after. Record pytest counts
before/after (identical — no tests added).

1. **The ledger rides the replay.** Seed a dossier with entries, resolve its last
   `planning_question` → the enqueued replay job's argv ends with `--dossier-learnings <path>`,
   the file exists, its content lists every entry with structured origin front-matter, and the
   rest of the argv is byte-identical to the stash (diff them).
2. **Empty ledger, unchanged argv.** A dossier with zero entries: no flag appended, no file
   written — the enqueued argv equals today's shape exactly.
3. **`cmd_plan` reads it.** Invoke `cmd_plan` with `--dossier-learnings <path>` →
   `context.metadata["dossier_learnings"]` carries the file's text; without the flag → the
   metadata key is absent, and every existing behaviour (including `--clarifying-answers`'s) is
   unchanged.
4. **The packet carries it.** Draft a `feature_spec` packet on a dossier with entries → the
   payload's `dossier_learnings` array mirrors the ledger rows with `origin_id` references, and
   the packet's producer/provenance fields are unchanged. On a dossier with zero entries → the
   key is absent from the payload (assert `key not in payload`, not `payload.get(...) is None`).
5. **Admission is untouched.** `git diff` shows no change under `agent_core/packet_admission.py`;
   a signed packet carrying the array admits exactly as one without it (run both through
   `require_admitted_packet` in the scratch — same verdict).
6. **Registry honesty.** `packet_types.py`'s six types remain six; `get_packet_type_spec` still
   raises on an unknown type; `feature_spec`'s `required_fields` are untouched (only
   `optional_fields` grew). `verify_packet_wiring()` still passes for all six.
7. **Baseline + diff scope.** `uv run pytest` count identical before/after (report both) ·
   `git diff --stat` shows `_helpers.py`, `plan_build.py`, `packet_types.py` only.
