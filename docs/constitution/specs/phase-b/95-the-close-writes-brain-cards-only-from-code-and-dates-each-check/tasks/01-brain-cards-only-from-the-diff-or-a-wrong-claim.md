# Task 01 — Brain cards only from the merged diff or a wrong claim; labelled ops on the card

**Spec:** [phase-b/95](../spec-plan.md) · VD1–VD4, VD8 · session A · no migration

## ⚠️ Before you start

- Specs 93 (`build_records` in the decision record) and 94 (claim check gone) must be logged done.
- Read the spec's VD1–VD4, VD8, *What stays unchanged* and Review Notes 1–4, 7.
- Read [ADR 0253](../../../../../decisions/0253-the-close-writes-a-brain-card-only-for-a-code-backed-behaviour-change-or-a-wrong-claim-and-each-section-shows-when-it-was-last-checked-against-code.md) §1–§4 and 0251's Decision section.
- Read `agent_core/close_proposals.py` and `agent_core/cli/close_update.py` in full before editing.
- Graph first; no CLI re-index (N2). No new test (K7). No commit (K8).

## Steps

1. `agent_core/close_proposals.py::propose_close_amendments`: add a `findings` argument (the finding blocks for
   this section). Apply VD1's evidence rule and labelling. Count `dropped_record_only`.
2. `agent_core/prompts/close_proposals/system.md` and `propose.md`: VD8's rule and a "Findings from local Mode A"
   slot; `prompt_version: 3`.
3. `agent_core/cli/close_update.py`:
   - read `build_records` and the signed `feature_spec` evidence (VD2);
   - build the finding blocks per section;
   - add repo-docs refs to `extra_repo_docs_pages`;
   - apply VD3's section selection;
   - store `label` and `evidence` on each op in the card;
   - print `dropped_record_only`, `findings_used` and `repo_docs_pages_from_findings` in the job output;
   - apply VD9: the `merged code not read` output, the brief line, and the one summary line on every run.
4. `agent_monitoring/frontend/src/pages/Approvals.tsx` close-card renderer (`:270-299` region after spec 94) and
   `copy.ts`: the per-op tag and the evidence line (VD4).
5. Reconcile `docs_sync` sections: map/03 (the close flow), map/04 (the `close_proposal` card payload).
6. Append the implementation-log entry.

## Evaluation Criteria

1. **Behaviour.** A stub close, with a merged diff that changes a line §08 states and a stub model returning 2 ops
   (one quoting the diff, one quoting only the signed record), opens a §08 card with exactly 1 op labelled
   `behaviour`. The job output says `dropped_record_only: 1`.
2. **Correction (fault A3).** No merged diff. A build record with `E2` wrong (`ref` §12, `code_ref`, note) and a
   stub op quoting the finding opens a §12 card with 1 op labelled `correction`. Exactly 1 model call is made (§12 only).
3. **Nothing to do.** No diff and no build record → 0 model calls, 0 cards.
4. **Never 05/09 (Review Note 4).** A wrong finding with `ref` §05 opens no card; the job output lists it under
   "not written (section closed to the close)".
5. **Repo docs.** A wrong finding with `ref` = a repo-docs page key adds that key to the re-read's
   `extra_repo_docs_pages` (print the argv or the call args). Stale pages are still rewritten.
6. **One card per section (Review Note 7).** §12 with one behaviour op and one correction op → 1 card, 2 labelled ops.
7. **Label from code (Review Note 1).** A stub op that claims `"label": "correction"` but quotes the diff is
   stored as `behaviour`.
8. `cd agent_monitoring/frontend && npm run build` exits 0. On a local stack, the §12 card shows a "Correction" tag
   and the evidence line (Playwright or a screenshot).
9. `uv run python -m py_compile agent_core/close_proposals.py agent_core/cli/close_update.py` exits 0.
10. Targeted existing tests, end of session: run `grep -rl "close_proposals\|close_update" tests` and then
    `uv run pytest <those files> -q`. All pass; record the line.
11. **No silent zero (VD9, Review Note 8).** A stub close with a merged PR whose files call raises: 0 behaviour
    ops, the output prints `merged code not read: <reason>` and the summary line ends `merged code not read`, and the
    request's brief gains the "could not read the merged code" line (read it back from the scratch DB). A close with
    no PR prints `merged code no PR` and adds no brief line.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md` (stream `agent-context`).
- map/03 and map/04 updated.
