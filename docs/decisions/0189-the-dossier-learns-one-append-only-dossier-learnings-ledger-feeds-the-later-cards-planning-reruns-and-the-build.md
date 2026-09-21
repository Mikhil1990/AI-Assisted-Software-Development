# 0189. The dossier learns: one append-only `dossier_learnings` ledger feeds the later cards, planning re-runs and the build

**Status:** Accepted
**Date:** 2026-09-21
**Unit:** **U12** ([unit-catalog.md](../roadmap/unit-catalog.md) § U12) · stream `agent-context` → `frontend-ux`
**Scopes:** spec [phase-b/60](../constitution/specs/phase-b/60-the-dossier-learns/spec-plan.md)
**Builds on:** [ADR 0108](0108-the-planning-question-is-a-routed-gate-whose-answer-reruns-planning.md)
(the one forward-learning loop that existed before this decision),
[ADR 0062](0062-recommendations-are-their-own-record-type-never-an-approval-row.md) (recommendations
are their own record type; promotion never mutates the row),
[ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 (the six packet types are frozen — no seventh type here),
[ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)
§1 (the sequence helper is the one source for which step is live and which steps preceded it),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1/§2 (one owning persona per step; the promotion verb's check shape),
[ADR 0024](0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md)'s
one-authored-source discipline as applied by the unit (the ledger *references* the row it came
from), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(a learning is surfaced context, never an enforcement input),
[ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
§2 (stands — no per-dossier drafting is re-introduced; §4),
[ADR 0188](0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md)
VD5 (the open-request render boundary this decision now fills),
[ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
(the card-render and additive-dossier-key precedents the read paths reuse).

## Context

The 2026-09-20 review found that a request's decisions do not learn from each other. Everything
below was read from code, not from docs:

- **The one forward loop:** `planning_question` (unit D16, ADR 0108). `_maybe_resume_planning`
  (`agent_monitoring/api/_helpers.py:4823`) composes every resolved question's Q/A into one
  `--clarifying-answers` file and appends it to the stashed replay argv — planning re-runs with the
  answers of record. Nothing else in the request flows forward.
- **The §11/§12 send-back dead-ends.** `api_send_back_dossier_section` (`_app.py:5120`) writes the
  reason into the dossier's meta claims under `section_sent_back` and returns. The only reader is
  `_helpers.py:5772` (U11's close-time digest input). No re-invocation, no later gate, no card.
- **Conditions and recommendations dead-end.** `approve_with_conditions` stores `conditions_json`
  on the approval (`_helpers.py:5305`); the SPA renders it once in `DecisionActions`. The
  `RecommendationsBlock` renders each recommendation once under its gate (ADR 0062: "advice, never
  a signature, never satisfies a gate") — and no machine ever reads either again.
- **ADR 0185 sequences the decisions** — one live step at a time, just-in-time opening — **but
  carries no information between them.** The §11 signer's card opens with no trace of what §12's
  owner said when they sent their section back two steps earlier.
- The dossier's sections are statuses only (`types.ts` `Dossier`/`sections`); §03's artifact is the
  `feature_spec` packet and §01's is the request text + RICE (ADR 0187) — there is no per-dossier
  accumulation object anywhere. U10 built the read-shape for artifacts; U11 built the *close-time*
  record and explicitly parked the while-open accumulation as "U12's" (ADR 0188 VD5).

## Decision

### 1. The object: one append-only `dossier_learnings` table — not a JSON column

One table, both backends (guardrail A7), added by **one migration (`0063`)** — the spec's only
migration:

| Column | Meaning |
|---|---|
| `id` | PK |
| `dossier_id` | the request this learning belongs to |
| `tenant_id` | tenancy, `≡ org_id` (ADR 0067) |
| `origin_kind` | `gate` \| `section` \| `recommendation` |
| `origin_type` | the gate type (`feature_scope`, `test_coverage`, …) or section key (`11`, `12`) |
| `origin_id` | the approvals / recommendations row it came from — **a reference, never prose** (ADR 0024) |
| `event` | `sent_back` \| `approved_with_conditions` \| `rejected` \| `recommendation_promoted` |
| `text` | the reason, the conditions, or the promoted recommendation body — verbatim |
| `author_persona` | the slot that acted (or the recommendation's author's persona) |
| `author_user_id` | who acted |
| `created_at` | when |
| `visibility` | `org` — the only value v1 writes; the column exists so a later unit can narrow without a migration |

**Append-only like an ADR ledger:** there is no UPDATE path and no DELETE path; a later decision
that changes the picture writes a *new* entry. Store helpers `create_dossier_learning` /
`list_dossier_learnings`, added to `db.py`, `db_sqlite.py` **and** `db_postgres.py` together,
re-exported from `db.py`.

A JSON column on `dossiers` was rejected (below): four concurrent write sites read-modify-writing
one row is the lost-update shape, and it would be the third accumulation blob on `claims_json` —
the exact shape that already dead-ends.

### 2. Write paths: four events, deterministic, server-side, at resolution time, no LLM

Exactly these four — nothing else writes the ledger:

| Event | Written by | When |
|---|---|---|
| `sent_back` | `api_send_back_dossier_section`, beside the existing `section_sent_back` meta write | a §11/§12 owner sends the section back with a reason |
| `rejected` | the shared resolve dispatch (`resolve_approval_decision` / `_approve_dossier_gate`) | a dossier-bound gate resolves `reject`/`kill` with a reason |
| `approved_with_conditions` | the same dispatch, from the `conditions_json` it already stores | a gate resolves with conditions |
| `recommendation_promoted` | the new promotion route (§3d) | a human promotes a recommendation (below) |

**Promotion is a human verb, not an automatic copy.** A new route,
`POST /api/dossiers/{dossier_id}/recommendations/{recommendation_id}/promote`, resolves the owning
persona of the gate the recommendation is attached to (or the org admin as substitute) — ADR 0151
§2's check shape, CSRF-protected. Promotion **copies** the recommendation's body into a new ledger
entry whose `origin_kind` is `recommendation` and whose `origin_id` references the row; **the
recommendations row is never mutated** — ADR 0062's boundary survives intact: a recommendation is
still structurally incapable of satisfying a gate (the resolution path still cannot see the
ledger), and promoted advice reaches later readers as *context*, never as a decision.

**Planning-question answers are not a fifth event.** They already flow forward through D16's
`--clarifying-answers` channel; duplicating them into the ledger would create two carriers for one
fact (ADR 0024's discipline). The ledger references; it does not re-record the answers.

The write is best-effort within the resolving transaction's own semantics: a learning write
failure is logged and surfaced, and **never** fails the resolution the human just made (a ledger
row is context; losing one must not corrupt the decision of record).

### 3. Read paths — exactly four, and nothing else (the scope this unit exists to contain)

**(a) Gate cards — "What earlier steps learned".** When a step is live, its card pre-fills a
read-only block listing the ledger entries whose origin step **precedes the live step in the
request's stored sequence** (ADR 0185's sequence helper is the one ordering source — no second
ordering). All four event kinds render, `created_at` order. On a grandfathered
(`sequenced: false`) request — where there is no sequence to compare — the block shows all entries
in `created_at` order. The block is content, never a control (ADR 0162); it renders on the request
page's cards, the one deciding place (ADR 0184 §2). Entries are **not** filtered by persona of the
reader: the sequence position is the filter, because a §11 signer who cannot see why §12 was sent
back is exactly the blind hand-off this unit exists to end.

**(b) Planning re-runs — the ledger rides the existing replay argv.** `_maybe_resume_planning`
(the same helper that threads `--clarifying-answers`, and any other enqueue that resumes planning
on a dossier — a recycle's regeneration job, a re-cut's replay) composes the dossier's ledger into
a learnings file and appends **`--dossier-learnings <path>`** to the stashed replay argv, used
verbatim — never reconstructed, the same rule D16 records. `cmd_plan` reads the file into
`context.metadata["dossier_learnings"]`. An empty ledger means no flag and no file — the argv is
byte-identical to today's.

**(c) Build — the ledger rides the `feature_spec` packet's payload.** The `feature_spec` type's
**optional payload fields** (in `packet_types.py`) gain `dossier_learnings`: an array of
`{event, text, origin_type, origin_id, author_persona, created_at}` written by planning when it
(re)drafts the packet, each entry carrying its structured `origin_id` reference — ids in data, not
in prose (ADR 0024). **No seventh packet type is minted**: ADR 0099 §3 froze the six types and
ADR 0103 §7 names the one condition under which a seventh is argued (unit A2); this is not it.
The build consumes the ledger through the existing `feature_spec` admission path — nothing about
admission, provenance (`producer='agent'`) or the envelope changes.

**(d) While open — "What was learned so far" on the request page.** `GET /api/dossiers/{id}` gains
an additive `learnings` key (the U10 `section_artifacts` precedent: composed server-side on read,
absent on older API responses) rendering the full ledger for the dossier, newest first, on the
open request. This is distinct from U11's close-time `## The decision record` (ADR 0188 VD1) —
that section is the closed artifact; this block is the living one. ADR 0188 VD5 explicitly parked
the open-request render as U12's; this decision fills it. Recommendations that were **not**
promoted do not appear (they are visible in their own blocks, ADR 0062).

### 4. ADR 0176 stands — no drafter is re-invoked for a dossier's own section text

The product owner confirmed 2026-09-21: **nothing in this decision re-invokes a drafter for a
dossier's sections.** The ledger is input to *humans* (the cards, the while-open block) and to
*planning/build runs* (§3b, §3c); section text stays product-scoped, drafted by the baseline
machinery ADRs 0176/0135/0136 already derive it with. A send-back's content owner is a human
reading the reason — on the sending card, on later cards, and on the while-open block — not a
model pass. Amending ADR 0176 was considered and rejected; no second ADR is written.

## Rejected alternatives

- **A JSON column on `dossiers` (claims or a new column).** Rejected: four concurrent write sites
  (send-back, resolve, promotion, future) read-modify-write one row — lost updates with no
  constraint to catch them — and it would be the third accumulation blob inside `claims_json`,
  whose `section_sent_back` entry is the dead end this unit exists to fix. A queryable table is
  also what read paths 3a/3d need without loading and parsing JSON per card.
- **A seventh `feature_learnings` packet type.** Rejected: ADR 0099 §3 froze the six types, and
  ADR 0103 §7 recorded the one legitimate seventh-type candidate (Incident Learning → Code
  Correction, gated on unit A2). A ledger is a record that accumulates per dossier — not a
  producer/consumer document exchange — and a packet versioning a learning would let a *superseded*
  packet carry stale learning as if it were current.
- **Automatic promotion of kept recommendations at resolve time.** Rejected by the product owner:
  promotion is the judgement that this advice should reach later gates and the build as context —
  a machine making that call decides what later readers are bound by. Automatic would also flood
  the ledger with every kept note, the noise ADR 0062's own `409`-on-resolved rule guards against.
- **Filtering card entries by the reading persona.** Rejected: it re-creates the blind hand-off —
  the §11 signer is exactly the person who needs §12's send-back reason. Sequence position filters;
  persona does not.
- **A fifth `planning_answer` event duplicating D16's answers into the ledger.** Rejected: two
  carriers for one fact (ADR 0024). The answers ride `--clarifying-answers`; the ledger references.
- **Letting a learning re-open, block, or time out a gate; auto-writing a section from one.**
  Rejected — ADR 0039 (surfaced, never enforced) and ADR 0093 stand unchanged; see Review Notes.
- **Making ledger entries editable or deletable.** Rejected: append-only like an ADR ledger; a
  correction is a new entry.

## Consequences

- **One migration (`0063`)**, both backends, mirrored store helpers (guardrail A7) — the spec's
  only migration, living in its first task.
- **One new route family** (the promotion verb — guardrail K3, recorded here); the additive
  `learnings` key on the dossier read is not a new route. The `map/05` route row, the `map/04`
  data-contract rows and the `map/01` invoked-by row are the reconcile set and move with the build
  — **no `map/` edit was made in the Mode A session** (no code changed; N17).
- **`feature_spec`'s declared shape widens by one optional field** — customer uploads never produce
  `feature_spec` (it is agent-produced), so the shape review's inputs are unchanged; admission is
  unchanged.
- **A planning replay gains one argv flag** — the stashed argv of any in-flight request predates
  it; the helper composes and appends at replay time, so no stored argv migrates.
- **U13's boundary is drawn here:** U13's `decisions_verified` rows live on the `feature_spec`
  packet and record *methodology* (what was settled before build); this ledger records *gate
  learnings* (what the humans and runs said while deciding). Different objects, different tables —
  U13 must not write `dossier_learnings` rows, and this ledger must not grow decision-row keys.
- **The write path stays LLM-free.** Every entry is the verbatim text of a human-typed reason, a
  stored conditions list, or a promoted recommendation body — deterministic server-side writes at
  resolution time, per the unit's decision 2.
