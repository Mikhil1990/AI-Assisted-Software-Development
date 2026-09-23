# 0196. The Feature Brief is rendered, versioned and pinned — never signed, never blocking, in the runtime context bundle

**Status:** Accepted
**Date:** 2026-09-23
**Unit:** **U15** ([unit-catalog.md](../roadmap/unit-catalog.md) § U15) · stream `agent-context` → `frontend-ux`
**Scopes:** spec [phase-b/65](../constitution/specs/phase-b/65-the-feature-brief/spec-plan.md)
**Builds on:** [ADR 0194](0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
(the brief's shape), [ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
(the append/composition contract), [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1/§2/§4 (show the artifact; rendering never changes what is signed; one card for every viewer),
[ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
§1/§3 (the section cards and their empty-state contract), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify — agent-written content is `observed`, never a signature), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surface, never enforce), [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§1/§2 (the context bundle's composition rule and its pinning pattern), [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
/ [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) (one shell, no
persona-keyed rendering).

## Context

ADR 0194 decided what the brief is and where it lives; ADR 0195 decided how it accumulates. Three
rendering-and-contract questions remain, and each has a cheap wrong answer that a naive
implementation would ship:

- **The §01 dump.** `Dossier.tsx`'s §01 card renders the product baseline's §01 text verbatim
  (`BaselineArtifact`) — the product's whole introduction standing in for the feature's scope,
  the exact merge `copy.ts`'s `ARC42_SECTION_LABEL` comment warns against. But the §01 card's
  closing gate (`feature_scope`) *does* ratify the product's §01 row — the baseline artifact is
  what the signer signs, and [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  §1 forbids hiding it. "Replace the dump" cannot mean remove the signed document.
- **The signature question.** [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
  §1 signs a plain-language summary *with the artifact it summarizes*, so the summary cannot
  drift from what was attested. The brief spans gates and changes after intake — if it were
  signed, every append would stale every earlier signature, manufacturing the churn
  [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)'s
  surfaced-never-enforced posture exists to keep out of the resolve paths.
- **The bundle question.** `GET /api/runtime/context` deliberately excludes the digest and
  compiled skills ([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
  §1). Whether the brief enters the bundle is currently unanswerable from any doc — it must be
  named either way so the exclusion/inclusion is on the record.

## Decision

### 1. The brief is never signed; it is versioned and surfaced

**No gate signs the brief, and no signature act changes because of it.** Every gate keeps
signing exactly the artifact it signs today (the level-1 dispatch, the `feature_spec` packet, the
baseline section, the UX diff). The brief is context — agent-written and `observed`-grade
([ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)): it can
never be ratified, never go stale *as a signed thing*, and never appears inside any packet's
signed payload. [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1 binds the brief *productionally*, not attestationally: each append's prose is written in the
same call that produced that gate's artifact, appends cite (never paraphrase) a `plain_summary`
that *was* signed with its packet, and nothing rewrites what a gate already signed.

**The brief carries a monotonic integer `version`** (ADR 0194 §1's shape): the intake draft is
v1; every append — including the deterministic resolve-time ones — bumps it. The version exists
to be **surfaced, never enforced** ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)):

- Every card that renders the brief shows "Feature brief v\<n\> — last appended \<by whom, from
  which gate\>, \<when\>".
- The composed log shows each entry's brief version, so a reader can see what the next gate
  actually knew — "what happened so far" without retroactive certainty about it.
- Nothing in any resolve path reads the version, refuses on it, or warns-blocking on it. A
  mismatch between a signer's memory and the current brief version is information for a human,
  rendered as text.

### 2. Rendering: the brief leads as context; the signed artifact stays — addition, not replacement

**Dossier §01 card (and §03, same shape).** When a brief exists, the card's lead content is the
brief — its `meaning` section and its `decisions_needed` questions — headed as the feature's own
scope ("What this request means", "Decisions this feature needs"). The `BaselineArtifact` — the
product's §01 text, its version, its last-signed line, its prose diff — **stays on the card
below the brief, unchanged in shape** ([ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
§1's artifact contract holds for the §11/§12 signers and for §01's ratifying gate alike). The
brief is an **addition that finally separates the two documents** `copy.ts` says not to merge:
the feature's own scope narrative on top, the product's introduction (the thing actually signed)
one disclosure below. No brief (failed pass, pre-migration dossier) renders the card exactly as
today — skip-on-absent, no empty bordered box, the [ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
§3 empty-state contract. The staleness line is rendered from `sources` vs the stored rows at
read time ("drawn from §01 v4; §01 is now v5, last signed … by …") — text, never a blocker.

**The level-1 card.** The card keeps its `request_text` / kind / raised-by lead and the persona
checklist, and gains three things, all rendered identically for every viewer
([ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§4): the brief (meaning + decisions needed — this is what replaces "the PM signs the scope
without seeing it"); the **dispatch** — the touched blocks, seams with their consumer states
(`unknown consumers — human check` carried through verbatim, ADR 0093 §5), and affected repos,
joined from `patch_data.dispatch`, which has been stored and unrendered since ADR 0094 §2; and
the staleness line for the sections the brief drew from. The dispatch render joins roster rows at
read time from the stored keys — the card never re-runs the join, never re-derives scope
hosted-side ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)).

**Every later gate card.** Each gate card that today shows only its artifact gains the composed
"what happened so far" log (ADR 0195 §1) above the artifact — one card for every viewer, the
log identical for all of them. The artifact keeps its position as the thing the sign control
attests ([ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1); the log is context above it, never a gate condition, and a log that fails to compose
renders its honest failure state with the sign controls untouched (fail-open display, fail-closed
gates — [ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
§3's asymmetry).

### 3. The brief enters the runtime context bundle — named, not silent

**Included.** `GET /api/runtime/context`'s `dossier` half (given `dossier_id`) returns the brief
verbatim (`meaning`, `touches`, `decisions_needed`, `sources`, `appends`, `version`) plus the
composed log; `context_version` gains one item per dossier: `["feature_brief", dossier_id,
version]`.

The reasoning, against [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§1's own exclusion criteria: the digest is excluded because it is a *gate input*, and compiled
skills because they have *their own route* — the brief is neither. It is dossier-scoped context
composed from stored rows, which is precisely what the bundle's `dossier` half already is (the
required-packet status and the verbatim `repo_handoff` ride there today). The planning runs that
consume the bundle are exactly the consumers the owner's intent names — a plan drafted against
"what happened so far" stops re-asking what an earlier gate already settled. And pinning is
already the bundle's semantics (§2): a submission carries the `context_version` it was drafted
against, so a brief that grew after drafting is **surfaced** at mark-ready, never enforced —
the pattern this ADR's §1 already adopts. Excluding it would have been defensible only if the
brief were human-gate-only context; the intent's own wording ("the shared context at every human
gate", with planning's questions among the things it carries) makes it cross-gate context, and
the bundle is how cross-gate context reaches a runtime consumer.

**Never the brief alone:** the bundle keeps returning the full artifact set alongside it — the
brief is context about the artifacts, never a replacement for any of them (§2's rule, one more
time).

## Consequences

- `Dossier.tsx` and `Approvals.tsx` gain brief/dispatch/log renders; `copy.ts` gains the card
  headings. All additive, all skip-on-absent; a pre-migration dossier renders byte-identically.
- `runtime_context.build_runtime_context` gains the brief and one `context_version` item — the
  bundle's shape changes for dossier-scoped calls, so a plan drafted after this ships pins
  against the new version set. The bundle contract ([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
  §1's list) is amended here, on the record.
- Reconcile set that moves with the build: `map/05-surface-map.md` (the bundle contract row, the
  approval-card surfaces), `map/04-data-contracts.md` (`context_version` items), `map/03-runtime-flows.md`
  (the level-1 and gate-render rows), `map/01-feature-map.md` (touched files).

## Rejected alternatives

- **Replace `BaselineArtifact` on the §01 card with the brief.** Rejected: the §01 gate ratifies
  the product's §01 row; hiding the signed document behind the brief breaks
  [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  §1 and [ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
  §1 — the constraint "addition, not replacement" is not arguable from the evidence, it is
  entailed by it.
- **Sign the brief at each gate** (a per-gate attestation of the current brief). Rejected: it
  multiplies signatures per persona ([ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s
  queue-bloat failure), makes every append stale the last gate's attestation, and attests a
  summary *of other artifacts* rather than an artifact — ADR 0114's rule is about the summary
  that ships *with* an artifact, and the brief ships with none.
- **Exclude the brief from the bundle** ("humans read it, tools don't"). Rejected on the record
  per §3: the planning consumers are runtime-side, and the bundle is the one sanctioned read they
  already make ([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
  §1). Left unrecorded, the exclusion would have been re-litigated at build time.
- **Persona-keyed brief rendering** (more detail for technical viewers). Rejected:
  [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  §4 rules out layering by viewer persona; a viewer-chosen control is the only permitted variance,
  and v1 ships none.
