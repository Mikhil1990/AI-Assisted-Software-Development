# Task: answered clarifying questions surface as still-open on the final Design-phase feature_spec packet

You are fixing a defect in the hosted feature-planning flow of this repo (agent-platform monorepo —
Python, `uv`, FastAPI; read `CLAUDE.md` first and follow it). **Diagnose the root cause yourself from
the evidence below — this brief deliberately does not prescribe a fix.** The code pointers are where
the symptom was traced to, not a conclusion; the real defect may sit there or anywhere the data flows
through.

---

## What the owner observed (production, 2026-09-28)

A feature request went through the hosted flow: Feature Planning (Analysis) → questions to
stakeholders → Design run → more questions (UX, Tech Lead, Architect, PM, Security, Domain Expert) →
all answered → design re-drafted → final `feature_spec` packet. The substance of every answer **is**
in the final spec text. But the packet's **decision ledger** is wrong: questions that were answered
still appear as **open**, and `decisions_verified` is **empty** — so the Tech Lead's mark-ready card
reads as if those decisions were never made.

## Evidence — production trace (read-only `proddb` snapshot 2026-09-28T12:47Z)

Dossier `e9d3ed35-1d3a-4173-9e47-ab74ae48542e` ("Add SMS collector to Android app", org
`21fb7204-78dc-4a5f-bee7-bcc75bfee683`):

1. **Three rounds of gate questions, all answered.** Eight `planning_question` approvals on this
   dossier — intake round 1 (domain_expert, security_compliance), intake round 2 (product_manager,
   ux_designer, tech_lead), plan round 3 (tech_lead, ux_designer, architect) — every one `approved`
   with verbatim `patch_data.answers`, each resolution appended to the dossier's feature brief as a
   `gate_question` entry. Round-3 rows carry `planning_replay_action`/`planning_replay_argv` stashed
   by the producing run (`33562dea-…`, a `plan --phase design` run that ended `pending_clarification`).
2. **The replay ran and carried the answers.** Once the last pending question resolved, a replay job
   (`19ffc1b4-…`, submitted 12:31:51, succeeded 12:35:58) re-ran the design-phase plan with
   `--clarifying-answers /tmp/clarifying-answers-c8h78j4h/33562dea-….md` — every resolved round's Q&A,
   dossier-wide.
3. **The final packet.** `feature_spec` packet `cf1c33ec-6d17-4759-8944-05ecf2187ea9` (version 3,
   `supersedes` = `154d9c64-…` v2, created 12:35:48, status `draft`), payload keys:
   `acceptance_criteria, alternatives_considered, decisions_required, plain_summary, risks,
   spec_markdown, summary, _recycle_action, _recycle_argv`.
   - `decisions_verified`: **absent/empty**.
   - `decisions_required`: two rows — the dedup-key question and the permission-screen-timing question
     (`owner_persona` tech_lead / ux_designer). **Both were answered in round 3**, verbatim:
     - "What uniquely identifies an incoming SMS so the collector can guarantee exactly once…" →
       "The platform's own message identifier from the device SMS store, persisted locally as the dedup key"
     - "When is the SMS permission explanation screen shown…" → "Only when the user enables SMS
       collection from Settings, with Settings showing SMS as off until then"
   - The `spec_markdown` demonstrably reflects those same answers (dedup key, Settings flow, reuse of
     the notification collector's emit path, 60-day retention). Substance over ledger — the answers
     reached the text but not the structured ledger.
4. A `feature_spec_build` approval is pending on v3 for the Tech Lead — the mark-ready card renders
   the ledger from this payload, which is where the wrongness shows.

## Code trail (where the divergence was observed — verify, don't assume)

- `agent_core/cli/plan_build.py::_run_feature_planning` — compare how the **design-phase branch**
  (roughly lines 460–492) composes `decisions_required`/`decisions_verified` for the submission versus
  the **non-design branch** (roughly lines 494–506). The two paths do not treat the ledger the same
  way when clarifying answers are in context.
- `agent_core/agents/feature_planning.py::resolve_decision_claims` — what the non-design path uses to
  turn cited answers into `decisions_verified` rows, and what happens to a citation that resolves to
  nothing.
- `agent_monitoring/plan_submissions.py::submit_plan` (roughly lines 367–386) — the supersede
  carry-forward: an open row of the superseded packet that the re-draft neither lists nor closes is
  carried forward; the ledger row shapes are enforced there (`_ledger_rows`).
- Note the asymmetry in what the design branch carries: it intentionally takes some fields verbatim
  from the admitted Analysis packet (see the invariants below) — work out which parts of that are the
  defect and which are load-bearing, before changing anything.

## Constraints — while fixing, none of these ADR-defined behaviours may break

- **ADR 0190 (U13) — the decision ledger:** row shapes are exactly
  `decisions_required = {question, owner_persona, why_blocks}` and
  `decisions_verified = {question, answer, closed_by_persona, origin_id}`; keys are **omitted, never
  `[]`/`null`, when empty**; an open row of a superseded packet leaves the open set only by being
  cited closed; **the model's own words never become an answer** — a citation that resolves to nothing
  stays an open row. Whichever path produces the ledger, these hold.
- **ADR 0217 §3 / spec phase-b/77 (U34) — Design does not re-derive signed Analysis output:** the
  Design-phase submission carries `summary` and `acceptance_criteria` verbatim from the admitted,
  signed Analysis packet — never from the Design run's own LLM result. Ratifying §12 signs the
  Analysis packet and enqueues the Design run; the Design submission supersedes the Analysis packet
  through the existing supersede mechanic. A fix must not open a path where design-phase LLM output
  overwrites a signed requirement, nor break `analysis_only` submissions (no `feature_spec_build`
  gate on Analysis).
- **ADR 0177 §3 — every replay carries the dossier's prior answers** (not just the current round's);
  duplicate-question linking joins `(stage, normalized text)` per **ADR 0197 §4** — do not widen it to
  cross-stage copying as a side effect.
- **ADR 0108 — `planning_question` rounds** are surfaced, unbounded; the replay argv is used verbatim,
  never reconstructed.
- **ADR 0101/0103 — packet admission** unchanged: the design run admits the signed Analysis packet
  before anything else; a packet that fails admission still fails closed.
- **Closed decisions are not choices** (CLAUDE.md §2.3 step 6): the fix implements the ledger contract;
  it must not re-open or re-litigate any decided behaviour above.

## Process (binding — this is a Code-lane session)

1. Follow `/tech-change` — **docs → code → docs**, never code first. Read the spec plans the touched
   paths belong to (phase-b/77 phase-b/61, phase-d/30) **including their §Review Notes**, and the last
   two entries of `docs/status/direction-wedge.md`, before editing.
2. Record the test baseline before the first edit:
   `uv sync --extra dev --extra monitoring && uv run pytest` — expected `691 passed` (per §8). If it
   differs, say so before starting. Report the real after-result; name any criterion you could not
   verify and why.
3. **K7:** do not add tests unless the owner asks — propose what you would test and let them decide.
   **K8:** no commit/push/PR unless asked. **N18:** work lands on `main`, no branch.
4. Reproduce the wrong ledger deterministically before fixing (a unit-level reproduction through the
   same functions, not against production). Show it broken, then show it fixed.
5. If a contract or module edge changes, update the matching `docs/constitution/product/map/` row.
6. Close the loop: one dated entry in `docs/status/phase-b-implementation-log.md` (or the owning
   ledger per CLAUDE.md §9) — what changed, what was verified and by what signal, where the next
   session starts. The 2026-09-28 `docs/status/backlog.md` item and `docs/status/agent-context.md`
   entry describe this same defect; mark the backlog item done when the fix is verified.

## Done condition

A final Design-phase `feature_spec` packet produced after an answered round of gate questions carries
the answered questions as closed `decisions_verified` rows citing the recorded answers, keeps genuinely
unanswered questions open, changes nothing else about the payload shape or the gates — with every
constraint above still holding and the test suite green.
