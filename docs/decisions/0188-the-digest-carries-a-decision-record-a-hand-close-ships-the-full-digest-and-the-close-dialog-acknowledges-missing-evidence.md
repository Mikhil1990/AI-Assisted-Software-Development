# 0188. The digest carries a decision record, a hand-close ships the full digest, and the close dialog acknowledges missing evidence

**Status:** Accepted
**Date:** 2026-09-21
**Unit:** **U11** — the close story is recorded ([unit-catalog.md](../roadmap/unit-catalog.md) § U11,
found by the 2026-09-20 review) · stream `agent-context`
**Scopes:** spec [phase-b/59](../constitution/specs/phase-b/59-the-close-story-is-recorded/spec-plan.md)
**Builds on:** [ADR 0049](0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)
(the two-stage digest this extends — §1 adds a fifth deterministic body section, §2 reads §3's
"close enqueues Stage 2" to include the hand-close), [ADR 0186](0186-the-inbox-decides-in-place-again-and-an-admin-can-close-a-request-by-hand.md)
(the hand-close route whose blind spot this fixes), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(§3 surfaces and acknowledges, never blocks), [ADR 0179](0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md)
§4 (the merge-gate ledger is the *live* decision view; this ADR's section is the *close* one),
[ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
(plain language, written in the producing call), [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md)
(deterministic structure is never model-written), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
(decisions need a browser session — the digest is a render of recorded rows, unaffected).
**Does not re-open:** ADR 0049's stage split, input gate and retention (D6); ADR 0185/0179's gate
sequencing and closing-gate hold; ADR 0062 (recommendations never enter the record — they are advice,
not decisions); ADR 0066/0051 (the digest is a generated view, never hand-edited).

## Context

A request closed without shipping is the case with the most to learn from, and its digest is the
blind one. Verified against the code on 2026-09-21:

- `agent_core/agents/session_digest.py:85–119` — the four digest sections draw only from the bound
  session's runs' `ContextBus`. A session with no runs renders `_none recorded_` in all four. The
  mandatory close reason, the sign-off trail, the send-back reasons (`dossiers.claims_json` meta
  `section_sent_back`) and `approve_with_conditions` notes feed none of it.
- `agent_monitoring/api/_app.py::api_close_dossier` (the "Close without shipping…" route,
  `:4618–4663`) resolves every still-pending gate as `rejected`/`kill` with the reason, closes the
  dossier, records the experience entry, closes the bound session and writes the Stage-1 digest —
  and stops. It never enqueues the Stage-2 `write-session-digest` job and never calls
  `_materialize_and_index_session_digests`. The gate-approved close
  (`_close_bound_session_for_dossier`, `api/_helpers.py:5710`) does all three. So a killed request's
  digest stays the raw deterministic template and is never indexed into the docs bridge.
- The Evidence card's declare-absent flow (`Dossier.tsx`, the `Evidence` component) exists only
  inside Evidence; closing with required packets missing surfaces nothing about them.

## Decision

### 1. The digest gains a fifth body section — `## The decision record` — deterministic in Stage 1 and never LLM-redrafted

The section renders, in this order, from rows that already exist (**no migration**):

1. **The close and its reason** — the terminal event (`shipped` via the closing go/no-go, or
   `killed by hand` via the close route), who closed it, when, and the close reason. Read from the
   dossier's terminal `experience_entries` row (`event="killed"`/`"closed"` — the kill path records
   the reason there, `api/_app.py:4649–4652`); when the entry carries no reason (the approved path
   records none today), from the closing go/no-go approval's `reason` column. The close route keeps
   writing the reason into each killed gate's `approvals.reason` unchanged.
2. **Every resolved gate decision on the dossier, in resolution order** — one row per `approvals`
   row with `status != 'pending'`: the gate (type/persona), the **verb** (`approvals.decision`,
   migration `0045`), who resolved it (`resolved_by`) and when (`resolved_at`), **standing in for
   the assignee** when `resolved_by ≠ assigned_to` (the same derived rule the SPA's
   `resolverLabel` renders — no column exists and none is added), **decided by an agent — turned on
   by X** when `patch_data.auto` is set, the **reason** when the verb was `reject`/`kill`, and the
   **conditions** when the verb was `approve_with_conditions` (`approvals.conditions`).
3. **The send-backs** — one row per entry in `dossiers.claims_json` meta `section_sent_back`
   (`{section: {reason, by, at}}`), read via the existing `split_dossier_claims`.

An empty subsection says `_none recorded_` — the same degrade-to-empty posture as the other four.

**The render is deterministic and survives Stage 2 byte-identical.** `session_digest.py` stays
storage-free (its module contract): the caller assembles the rows above and passes them into
`render_digest`, exactly as it already passes `context_jsons`. `splice_llm_body` keeps the
frontmatter and H1 and is extended to re-append the decision-record block after the LLM's four
narrative sections — Stage 2 may redraft the narrative *around* it, never the record itself
(ADR 0006: deterministic structure is never model-written). The decision-record inputs are also
added to `assemble_session_input_document`'s input document — ADR 0049 §3 step 1 already names "the
dossier's ratified sections and gate resolutions" as its content, so this completes that intent.
The Stage-2 prompts are **not edited** (K9).

### 2. Manual-close parity: the hand-close is a dossier close, and gets everything a dossier close gets

`api_close_dossier` replaces its inline session-close block with a call to
`_close_bound_session_for_dossier` — the same helper the approved path uses, which closes the bound
session, writes Stage 1, materializes + indexes into the docs bridge, and enqueues the Stage-2
`write-session-digest` job. **One code path, no parallel implementation** (N10): the route keeps its
own gate-resolution, dossier-close and experience-entry work; only the session/digest half is
delegated.

**`AGENT_REPO_ROOT` unset is a fail-open skip with a logged line** — already `_helpers.py:5734–5743`'s
behaviour, inherited by the manual path through the shared helper. ADR 0049 §3 is explicit: "a
digest always exists the moment a dossier closes — dossier close never blocks on, and never fails
because of, digest generation." A 503 on the close route would hold a user action hostage to
materialization config, which that ADR rejected; the digest stays in the DB either way and is
materialized by the next close that runs with the variable set.

This reads ADR 0049 §3's "dossier close enqueues a `write-session-digest` job" to include the
hand-close: ADR 0186's route is a dossier close in the lifecycle sense — it closes the dossier,
resolves its gates and records the terminal experience entry — and ADR 0049 was written when the
closing go/no-go was the only close that existed. The gap is a defect against that intent, not a new
contract; this ADR records the reading.

### 3. Close-time evidence: the dialog lists what is owed, and the admin explicitly acknowledges — it never blocks

When the hand-close dialog opens, it shows a **summary of the required packets that are absent or
unsigned** — the same owed list the Evidence card already computes (missing required documents
first, then yellow conditions), from the same `fetchRequiredPackets` + dossier-yellow data the card
uses. Above the close button sits an **explicit acknowledgment**: *"I know these documents are
missing"* — required to tick before Close is enabled whenever the list is non-empty, alongside a
**link to Evidence** where the declare-absent flow already lives for a proper, reasoned absence.

- **Never blocks** (ADR 0039): the tick is an acknowledgment, not a precondition that anything
  resolves on the org's behalf; a request with missing evidence can still be closed. The manual
  close is deliberately the escape hatch for old and stuck requests — it must not grow the closing
  gate's preconditions (ADR 0179 §1 is that gate's own ordering condition, untouched here).
- **Recorded, not just clicked**: the close request payload carries the acknowledgment and the owed
  list at close time; the route writes both into the terminal experience entry's payload, and they
  flow into the digest's decision record (§1) — so the close story says *what was known to be
  missing when it was closed*, not only that it was closed.
- The declare-absent flow stays owned by the Evidence card — the close dialog links to it rather
  than duplicating it, and no packet-creation machinery enters a kill path.

### 4. The decision record is the close artifact, not a living object

The section renders **only after close**, in the closed dossier's "What was learned" card — exactly
where the digest renders today (`Dossier.tsx:1913`). While a request is open, the decision state is
already rendered where it belongs: the per-gate sign-off and send-back lines on each section card,
and ADR 0179 §4's per-repo merge-gate ledger. A second live render would duplicate those and blur
into U12's living learned-context object, which owns the *open*-request memory. Here the record is
the close artifact, and its first render is its final one (Stage 2 redrafts around it, never it).

## Rejected alternatives

- **Killed digests deliberately stay Stage-1.** Rejected — the killed request is the case with the
  most to learn from; leaving it as a raw template and outside the docs bridge inverts the digest's
  purpose. The parity costs one delegation, not a new mechanism.
- **A 503 (or hard fail) on the hand-close when `AGENT_REPO_ROOT` is unset.** Rejected — ADR 0049
  §3's fail-open posture: a close is a user action mid-review and is never held hostage to digest
  machinery; the digest row exists either way.
- **The declare-absent flow inline, prefilled, in the close dialog.** Rejected — it duplicates the
  Evidence card's flow (two owners for one act) and puts packet-creation machinery into a kill
  path. The link + acknowledgment gets the honest record without the second surface.
- **A summary line only, no acknowledgment.** Rejected — the unit's done-when says missing evidence
  is "declared absent or explicitly acknowledged at close, not silently dropped"; a summary that
  closes silently is the dropped case with a courtesy note.
- **Blocking close while required packets are missing.** Rejected — ADR 0039: surfaced, never
  enforced. Also wrong for this route specifically: it exists to close what the normal path cannot.
- **Rendering the decision record while the request is open.** Rejected — §4: the live view exists
  on the section cards and the merge-gate ledger (ADR 0179 §4); the open-request memory is U12's.
- **A migration (a `close_reason` column, a standing-in flag, a decisions table).** Rejected —
  every input is an existing row or JSON key (verified §1); the record is a render, not a store.
- **LLM-drafting the record in Stage 2.** Rejected — ADR 0006/A8: who decided what and when is
  structure, not narrative; a model paraphrase of a sign-off trail is exactly the "number the model
  invented" failure in another costume.

## Consequences

- **`session_digest.py` gains the fifth section and its inputs parameter; `splice_llm_body` gains
  the preserve-and-reappend.** The Stage-2 prompts and `prompt_version` are untouched; the input
  document gains the decision-record inputs, so a job re-run over a changed record re-drafts honestly.
- **`api_close_dossier` shrinks**: its inline session-close block becomes the
  `_close_bound_session_for_dossier` call; its gate-resolution, dossier-close and experience-entry
  work is byte-identical, plus the acknowledgment payload from §3.
- **`CloseDossierRequest` gains the acknowledgment fields** (the owed list + the tick), and the SPA
  close dialog gains the summary, the tick and the Evidence link. Member visibility is unchanged —
  the route stays org-admin-only (ADR 0186).
- **No migration, no new route family (K3), no new job action, no new packet type, no prompt edit.**
  A task in this unit that reaches for any of them has found a gap in this ADR's premise and stops.
- **The docs reconcile set moves with the build** (the rows describe today's code until then):
  `map/03`'s close row and `map/04`'s digest + close-payload rows, `map/05`'s dossier payload
  (digest body gains the section), the digest's own doc heading in workflow 02 if it names the four
  sections, and `approval-model.md` only if it describes the hand-close's session half.
- **U12's boundary is drawn by §4**: this ADR owns the close artifact only; the living
  learned-context object starts where this section ends.
