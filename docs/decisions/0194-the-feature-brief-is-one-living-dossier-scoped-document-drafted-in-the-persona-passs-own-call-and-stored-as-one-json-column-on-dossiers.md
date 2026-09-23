# 0194. The Feature Brief is one living, dossier-scoped document, drafted in the persona pass's own call, stored as one JSON column on `dossiers`

**Status:** Accepted
**Date:** 2026-09-23
**Unit:** **U15** ([unit-catalog.md](../roadmap/unit-catalog.md) § U15) · stream `agent-context`
**Scopes:** spec [phase-b/65](../constitution/specs/phase-b/65-the-feature-brief/spec-plan.md)
**Builds on:** [ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
(the Feature Dossier is the work object — the brief is a facet of it, not a sibling object),
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§1/§3 (the persona computation this widens), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§1/§2 (level-1 is LLM-free and always opened — the brief is drafted in the `open-dossier` job,
never in the gate), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) as
amended by [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
(any brief-writing LLM call runs runtime-side in a job), [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1 (the plain-language text is written in the call that produces the artifact), [ADR 0183](0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)
§3 (the fail-open job-pass shape this follows — persona pass, sign-off order, heading),
[ADR 0182](0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
§3 (a failure is recorded, rendered and swallows nothing), [ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
§3 (the pass's product-scoped inputs), [ADR 0024](0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md)'s
one-authored-source discipline, [ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)
(org ≡ tenant — no org-shaped scoping question to ask).

## Context

A work request opens the level-1 gate for the Product Manager (ADR 0182), and what the PM — and
every later persona — decides on is wrong in four ways, all read from the code on 2026-09-23:

- **The card shows the product, not the feature.** The dossier page's §01 card renders the
  product baseline's §01 text verbatim (`Dossier.tsx::BaselineArtifact`) — the product's entire
  introduction — where `copy.ts`'s own `ARC42_SECTION_LABEL` comment warns: *"a dossier's §01 is
  the feature's own scope, the baseline's §01 is the product's introduction … do not merge these
  two maps."* The UI merges them.
- **Computed scope is computed and dropped.** `level_1.compute_level_1_dispatch` derives the
  touched blocks / seams / realizations / repos — LLM-free, over-inclusive (ADR 0094 §1) — and
  it is stored on the gate's `patch_data.dispatch` (`_helpers.open_level_1_for_dossier`), but the
  level-1 card renders only `request_text`, kind, raised-by and the persona checklist
  (`Approvals.tsx`, the `isLevel1` block). The PM signs "the scope" without seeing it.
- **No staleness at the gate.** Nothing tells the PM when §01 was last signed, by whom, or
  against which version ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md):
  surface, never enforce — nothing surfaces it there).
- **No feature-expert synthesis exists at intake.** The no-PR `open-dossier` path reads no repo
  docs and generates nothing about the request but a heading and a persona list — while
  `_compute_and_store_required_personas` (`agent_core/cli/dossier.py`) already makes the
  strongest context read in the whole intake (product profile + every connection's mirrored
  docs + every stored repo profile, ADR 0176 §3) and uses it to produce only a persona set.

The owner's intent (2026-09-23, verbatim intent preserved): a **Feature Brief** — a living,
dossier-scoped document that acts as the shared context at every human gate. At intake an expert
pass (the existing Product Understanding agent, not a new one) reads request text + product
brain + stored repo docs and writes: what this feature means from a product-expert's point of
view, what it likely touches, and what feature decisions the requester / PM need to make. Every
later gate's producing agent appends to it. This ADR decides what the brief *is*; ADR 0195
decides how it accumulates; ADR 0196 decides how it is rendered, versioned and pinned.

## Decision

### 1. One brief per dossier, stored as one nullable JSON column on `dossiers`

`dossiers.feature_brief_json` (migration `0065`, both backends, `NULL` for every dossier that
predates it — never backfilled, the `work_kind`/`request_text` precedent). The stored shape:

```json
{
  "version": 3,
  "drafted_at": "…iso…",
  "drafted_run_id": "…open-dossier run…",
  "meaning": "…what this feature means, product-expert's view…",
  "touches": {"block_keys": ["…"], "seam_keys": ["…"], "repos": ["…"], "note": "…why these…"},
  "decisions_needed": [{"question": "…", "options": ["…"]?, "for": "requester|product_manager"}],
  "sources": [{"arc42_section": "01", "version_read": 4}],
  "appends": [ {"gate": "…", "run_id"?: "…", "packet_id"?: "…", "repo_connection_id"?: "…",
                "text": "…", "appended_at": "…iso…"} ]
}
```

Five content sections, exactly the owner's list — `meaning` (a), `touches` (b), `decisions_needed`
(c), `sources` (e, staleness notes), and the per-gate `appends` array (d, the learned-so-far
log's agent-authored half). Nothing else. In particular:

- **`touches` joins to the dispatch, it never duplicates it** ([ADR 0024](0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md)'s
  discipline, and `copy.ts`'s do-not-merge warning generalized): the pass stores block/seam *keys*
  and one line of "why" prose; the card joins them to the live `patch_data.dispatch` / roster
  rows at render time. The dispatch (ADR 0094 §2, deterministic) stays the single authority on
  what is touched; the brief's prose says what the join *means*.
- **`decisions_needed` carries options only where the pass is genuinely asking or was choosing**
  — [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
  §2's options rule applied at intake; a question with no real alternative carries no `options`.
- **`sources` records the version the pass read, never a judgement.** Staleness stays derived at
  render time from the stored rows, surfaced never enforced ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).

**Why a column, and not the alternatives:**

- **Not a new versioned table.** The brief has exactly one reader scope (the dossier's gates and
  page — reads that all ready exist through `db.get_dossier`) and no admission role, so a second
  table buys a second read path and a second store function set for nothing. The wiki precedent
  cuts the other way: one-per-object with in-place section state is what `dossiers.sections_json`
  and `claims_json` already are.
- **Not a packet** ([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3's six types stay frozen). Packets are the unit of *agent-to-agent exchange with admission*
  (ADR 0101); the brief is *human-gate context*, consumed by people and rendered on cards. Making
  it a seventh type would drag it into the admission boundary, the required-set computation and
  the shape-review machinery for zero consumption — the "seventh type" temptation ADR 0103 §7
  forecloses, and `packet_types.py`'s own VD12 list names where that argument may and may not be
  made.
- **Not payload on the primary run.** The brief spans gates and outlives any one run; the
  primary run is the `open-dossier` job's own run record, and per-run storage would fork the
  brief across re-opens and the PR path's separate run.

**Append concurrency is structurally bounded:** gates open in sequence, one live step per request
([ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)),
so concurrent appends are rare by construction; the append helper is still a guarded
read-modify-write that bumps `version` and refuses a stale write (retry once, then surface) —
cheap insurance, not an enforcement edge (ADR 0039).

### 2. The brief is drafted by widening the persona pass's own call — no second call

`ProductUnderstandingAgent.compute_required_personas` already makes the intake's one class-A call
with the full product-scoped context (ADR 0176 §3). **That same call's reply is widened to also
carry the brief draft** — the reply's JSON gains a `brief` object alongside
`required_personas`/`over_inclusive`/`over_inclusive_note`. This is
[ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1's economy applied at intake: the plain-language text is written in the call that produces the
artifact (here, the persona set and the brief from one read of the same inputs), never by a
second pass re-reading the same product profile, mirrored corpus and repo profiles to say it
again. The prompt change lives in the agent's own prompt construction (runtime-side, ADR 0015);
the kind prefix discipline of ADR 0183 has no analogue here — the brief is prose, not a signpost.

**The fail-open contract** (the persona pass and heading pass fail open per
[ADR 0183](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) §3; the brief
must too): a missing model, a transport error, or a reply whose `brief` object is missing or
malformed leaves `feature_brief_json` **NULL** and stores the reason as `brief_error` in the
dossier's meta claims — the `suggestion_error` shape ([ADR 0182](0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
§3, recorded, rendered, swallows nothing). **A failed brief never blocks intake**; the level-1
gate opens with or without it, and the card renders its honest empty state
([ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
§3's contract). A partially-parseable reply keeps whichever half parsed: the persona set and the
brief fail independently.

### 3. What the brief is not

- **Not signed, ever** — see [ADR 0196](0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed.md) §1.
- **Not a second ledger** — it joins the U12/U13 ledgers, never duplicates them
  ([ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)).
- **Not a workflow-definition layer** ([ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §8) — `decisions_needed` is advice a human answers through the gates that already exist, never
  a machine-executed sequence; it opens no gate, routes no gate, and nothing reads it back into
  any resolve path ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).
- **Not persona-routed in shape** — one brief, one rendering, every viewer
  ([ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  §4). Any *routing* of the questions it suggests uses the existing roster constants
  (`SECTION_ACCOUNTABLE_PERSONA`, the gate types in `_helpers.py`), never a new map.

## Consequences

- Migration `0065` adds one nullable column to `dossiers` in both backends; the store/append
  helpers land in `db.py` / `db_sqlite.py` / `db_postgres.py` together (guardrail A7).
- `ProductUnderstandingAgent.compute_required_personas`'s reply contract widens — its prompt,
  parse and the `open-dossier` job's storage step change; the persona-set behaviour is otherwise
  unchanged (a brief failure must not disturb the persona set, and vice versa).
- Reconcile set that moves with the build: `map/04-data-contracts.md` (the `dossiers` column and
  the reply contract), `map/03-runtime-flows.md` (the intake row's pass list), `map/01-feature-map.md`
  (the touched files). No route family change (K3 untriggered — no new `/api/*` family; the brief
  rides `GET /api/dossiers/{id}` and the runtime context, ADR 0196 §3).
- The `brief_error` state joins `suggestion_error` / `sequence_error` / `heading_error` as the
  fourth fail-open intake record — a fifth would signal the pattern needs a table, not a fifth key.

## Rejected alternatives

- **A `feature_briefs` table with version rows.** Rejected: versioning is satisfied by the
  in-JSON monotonic `version` (the brief is never admitted, never signed, never joined by
  version the way a packet is — ADR 0196 §1); a table's row history would be a second
  implementation of what `appends[]` already records.
- **A seventh packet type.** Rejected above (§1) — admission machinery for a human-context
  document; `packet_types.py` VD12 names the only condition under which a seventh type is argued,
  and this is not it.
- **A separate intake summarization pass** (a second class-A call for the brief). Rejected:
  [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
  §1's economy — identical inputs, one call.
- **Drafting the brief in the level-1 gate or the intake route.** Rejected twice over: level-1
  is LLM-free ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §1/§2) and the hosted app never executes ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)).
  The brief is drafted in the `open-dossier` *job*, exactly where the persona pass already lives.
