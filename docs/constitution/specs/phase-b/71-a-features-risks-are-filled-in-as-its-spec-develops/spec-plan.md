# Spec Plan: A feature's risks are filled in as its spec develops

**Status:** `decisions-closed` · 2026-09-24 · unit U21 · decisions closed 2026-09-24; ready to schedule · two sessions (A: `tasks/01`, SPA only, can ship alone; B: `tasks/02`, after U18 is built), no migration · [ADR 0208](../../../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md)
**Request:** [01-open-dossier](../../../requests/01-open-dossier/request.md) — [ADR 0209](../../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U21 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context` (session A is `frontend-ux`)
**Depends on:** session A depends on nothing. Session B depends on U18 (phase-b/68), because the QE layer is written by the hosted `qe-draft` job and its prompt directory.
**Governing ADRs:** [0208](../../../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) · [0136](../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) · [0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) · [0195](../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) §1 · [0202](../../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md) · [0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)

## Start here (Mode B sessions)

| Session | Task files | Reads first |
|---|---|---|
| **A** (`frontend-ux`) | [`tasks/01-the-risks-card-shows-three-layers.md`](tasks/01-the-risks-card-shows-three-layers.md) | ADR 0208 §1; `Dossier.tsx` §11 rendering |
| **B** (`agent-context`, after U18) | [`tasks/02-planning-and-qe-write-feature-risks.md`](tasks/02-planning-and-qe-write-feature-risks.md) | ADR 0208 §2–§3; ADR 0114; U18's implementation-log entry |

**No migration.** Feature risks ride on the `feature_spec` packet payload and on the brief's JSON
append entries. No new model call, route or packet type.

## Problem

A feature's Risks card (§11) shows nothing and tells the reader that "an org admin re-runs
understanding on Product". That instruction is wrong: §11 is derived from the product's incident
records whenever a repo is read (ADR 0136), and re-running understanding does not produce it. The
card also only ever shows product risks, never the feature's own. The owner, 2026-09-24: risks
start from incidents; if there are none, say so and say the section fills in as the spec
develops; the feature's own risks come after spec writing and after the build.

## Existing System Fit

- **The card:** `agent_monitoring/frontend/src/pages/Dossier.tsx`. §11 is a baseline section
  (`isBaselineSection`, ~line 641) rendered by `BaselineArtifact`, with the wrong empty text at
  ~lines 756–758.
- **The product layer:** baseline §11, derived by `baseline_deriver.py` from mirrored incidents
  (ADR 0136). Untouched by this spec.
- **The spec-writing layer:** Feature Planning's class-A reply is parsed by
  `feature_planning.py::_parse_plan_output` into `FeaturePlanResult`, heading by heading
  (`## Plain summary`, `## Alternatives considered`). `cmd_plan` / `cmd_level_2` build
  `feature_spec_payload` in `plan_build.py` (~line 476), and `plan_submissions.py` (~lines
  328, 440) carries the payload for a native plan. Planning already receives the "Past incidents"
  block (`feature_planning.py` ~line 115).
- **The after-build layer:** the QE reply is parsed in `qa_engineering.py::QeAgent.draft`
  (~lines 146–215). The hosted `qe-draft` job (U18) writes the brief append entry with
  `append_dossier_feature_brief`.
- **The composed brief:** `_compose_feature_brief_log` reads brief append entries for the card
  and the dossier view.

## Decisions Required

All rows closed 2026-09-24 by the owner's ruling, recorded in ADR 0208. None may be re-opened by a
build session.

| # | Decision | State |
|---|---|---|
| 1 | ~~What the Risks card shows, and its empty state~~ | closed — ADR 0208 §1 (three layers; the admin instruction is deleted; the two empty texts) |
| 2 | ~~Where a feature's risks are written~~ | closed — ADR 0208 §2 (in the planning call and the hosted QE call; no new call) |
| 3 | ~~Whether feature risks reach the product §11~~ | closed — ADR 0208 §3 (never) |

## Verified Decisions

1. **The two empty texts, word for word:** *"No incidents recorded for this product yet."* for the
   product layer, and *"Risks for this feature are filled in when its spec is written, and again
   after it is built."* for the feature layers when both are empty. When only one feature layer is
   empty, that layer's heading shows *"None found yet."* The sentence "an org admin re-runs
   understanding" is deleted.
2. **The layer headings, in order:** "From this product's incidents", "Risks found while writing
   the spec", "Risks found after the build". Each risk renders as its `risk` text, its `why`, and
   its `source` in muted text.
3. **The risk shape is `{risk, why, source}`,** all three non-empty strings. `source` names an
   incident, a touched block or a spec section. The parsers drop any risk without a non-empty
   `source` and log a warning; they never raise.
4. **Planning** (class A, `plan` and `level-2`). The reply gains an optional `## Risks` section
   with lines of the form `- <risk> — why: <why> — source: <source>`, parsed by a
   `_parse_risks` helper shaped like `_parse_alternatives`. `FeaturePlanResult.risks:
   List[dict]` defaults to empty. `feature_spec_payload["risks"]` is set only when the list is
   non-empty (the A7 omit-when-empty pattern). It is signed with the spec (the ADR 0114 payload-key
   precedent). The prompt says: name a risk only when the incidents, the touched blocks or the
   spec give a reason for it; omit the section otherwise. The rule text is added to
   `SHARED_RULES`, so the native `feature-planning` skill renders it too (ADR 0106), and the native
   path's payload carries `risks` through `plan_submissions.py` the same way it carries
   `plain_summary`.
5. **QE** (the hosted `qe-draft` job). The JSON reply gains an optional `risks` array of the same
   shape, derived from the diff. `QeAgent.draft` returns it (defaulting to empty), and the job
   writes it into its `append_dossier_feature_brief` entry as `"risks": [...]`. The job passes the
   product's §11 text into the prompt as a new input. The prompt lives in
   `agent_core/prompts/test_plan/`, which U18 creates. These risks are informational and never
   signed (ADR 0196).
6. **Where the card reads the feature layers.** The spec-writing layer reads the dossier's current
   `feature_spec` packet payload `risks`. The after-build layer reads the newest brief append entry
   with `gate == "test_coverage"` that carries `risks`. Both are already on the dossier view's data
   (the packet and the composed brief). If either is not, the dossier GET route adds a
   `feature_risks: {spec: [...], build: [...]}` field. That is a read-only addition, and it is
   recorded in `map/05`.
7. **`baseline_deriver.py` is untouched.** `git diff --stat agent_core/` for this spec must not
   list it.

## Scope boundary — not in this spec

- Promoting a feature risk into the product's §11. That stays a human edit.
- Any risk scoring, ranking or severity.
- A new risk agent or model call.

## Review Notes

1. **The product §11 is not a feature artifact** (ADR 0208 §3). Writing feature risks into the
   baseline would churn the section hash and mark every signer stale.
2. **A risk without a source is dropped, not shown.** An unsourced risk is the "for its own sake"
   output ADR 0199 rejects.
3. **Session A must not wait for session B.** The empty texts are correct before any feature risk
   exists, which is why session A ships alone.
4. **No second QE call for risks.** Risks come from the same reply as the test plan.
