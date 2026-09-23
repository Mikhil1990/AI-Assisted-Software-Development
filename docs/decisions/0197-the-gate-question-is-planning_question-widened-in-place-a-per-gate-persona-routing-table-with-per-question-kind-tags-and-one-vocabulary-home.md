# 0197. The gate question is `planning_question` widened in place: a per-gate persona routing table with per-question kind tags, machine-enforced at open time, and one vocabulary home

**Status:** Accepted
**Date:** 2026-09-23
**Unit:** **U16** ([unit-catalog.md](../roadmap/unit-catalog.md) § U16) · stream `agent-context`
**Scopes:** spec [phase-b/66](../constitution/specs/phase-b/66-the-gate-question-generalised/spec-plan.md)
**Builds on:** [ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
(the routed question gate — widened, never superseded), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1 (one owner per gate), [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§2 (options exist only where the agent is asking), [ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
§3 (cross-dossier question linking), [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§4 (one card for every viewer), [ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)
(rules authored once and rendered), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§1/§2 (level-1 stays LLM-free), [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 (no seventh packet type), [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§2 (dossier-scoping).

## Context

Unit D16 built the routed clarifying question ([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md))
and it works — but it is locked to one producer, one moment, two personas: only
`FeaturePlanningAgent` opens the gate, only on a `needs_clarification` result, and only to
`{product_manager, domain_expert}` (`feature_planning.py::QUESTION_PERSONA_VOCABULARY:160`).
No other gate can ask a human a structured question. The QA owner at `test_coverage`, UX at
`ux_intent`, the PM at level-1 — none of them can *be asked* a question the producing agent
genuinely needs answered; the agent must guess or block.

The owner's requirement: **any gate's producing agent (the existing six-agent roster — no new
agents) may ask the right persona a question with options, routed so a technical question can
never land on a non-technical persona and a business question never lands on QE**, through the
same approval-card question-thread UI that already exists — no second mechanism.

Asked directly (2026-09-23), the owner ruled the routing shape: *"every persona will have their
types of questions — no generalisation, please"* — each persona is askable only for **their own
types of questions** (the domain `personas.md` already assigns them), never for whatever the
producer cares to ask; and confirmed machine enforcement (a per-question kind tag, validated)
and widening the type in place with no rename.

## Decision

### 1. The type is widened in place — the stored discriminator stays `planning_question`; no migration, no rename

The semantics generalise to any producing stage; the stored approval `type` string does not
change. This is not laziness, it is three arguments and a drain story:

- **The drain story is free.** Widened semantics are a strict superset: every existing
  unresolved `planning_question` row resolves through byte-identical code — the approve 422,
  reject-reason-as-answer, hold, kill, refuse-recycle, the last-pending-question drain and the
  duplicate linking all key on the one type constant (`PLANNING_QUESTION_GATE`,
  `db.create_planning_question_approval`, `db.find_planning_question_approvals`) and keep
  working for every stage unchanged. This is how ADR 0151 VD5 drained legacy `feature_spec`
  gates: naturally, by not touching the resolver.
- **A rename is pure churn.** `PLANNING_QUESTION_GATE`, two db helpers across three backends
  plus the `db.py` router re-export, `_approve_planning_question` / `_reject_planning_question`,
  the SPA's `copy.ts` keys and type checks, and every test that names them — all to change zero
  behaviour. CLAUDE.md §2's grouping rule prefers no migration; this session takes none.
- **No static check references the name.** `packet_types.py::verify_packet_wiring()` knows
  nothing of `planning_question` (verified) — questions are approvals, not packets
  ([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3 stands; no seventh type).

**The concept's name in prose, docs and card copy is "gate question"; the stored type value
stays `planning_question`.** The stash keys (`planning_replay_action` / `planning_replay_argv`)
keep their names too — they are opaque plumbing namespaced against D12's recycle keys, and
renaming them would be a data migration on short-lived rows for nothing.

### 2. The routing table: gate stage → persona → the question kinds that persona may be asked there

One authored constant, `GATE_QUESTION_ROUTING`, mapping **each producing stage** to the personas
askable there and, per persona, the frozenset of **question kinds** that persona may take at
that stage. A *kind* is the question's domain, drawn from a closed vocabulary where each kind
belongs to the persona(s) whose owned domain it is (`personas.md`'s "Owns" column — the owner's
"every persona has their own types of questions", transcribed, not chosen):

| Kind | The persona(s) whose own type it is |
|---|---|
| `product_intent` | `product_manager` |
| `business_rule` | `domain_expert` |
| `scope_priority` | `business_stakeholder` |
| `technical` | `tech_lead`, `architect` |
| `test_adequacy` | `qa_test_owner` |
| `ux` | `ux_designer` |
| `security_constraint` | `security_compliance` |

Derived, validated sets — never hand-maintained in parallel:

- `TECHNICAL_PERSONAS = {tech_lead, architect, qa_test_owner, security_compliance}` (declared;
  the roster's technical half) and `TECHNICAL_KINDS = {technical, test_adequacy,
  security_constraint}` (derived as the kinds whose owners are all technical).
- **Import-time invariants fail loudly** (raised when the module loads, the way
  `SECTION_ACCOUNTABLE_PERSONA` is transcribed rather than chosen): every persona named is in
  the roster (`personas.py::PERSONAS`); every kind named is in the kind vocabulary; a persona's
  kinds at any stage are a subset of that persona's own kinds (no cross-domain asking — the
  owner's "no generalisation"); a `qa_test_owner` entry admits only `test_adequacy` (business
  questions never to QE); a kind in `TECHNICAL_KINDS` appears only on personas in
  `TECHNICAL_PERSONAS` (technical questions never to non-technical personas). A bad row is a
  crash at import, not a silent mis-route at 3 a.m.

**Rows live only where a producing moment exists or a spec has named one.** Today exactly one
row is live — the Feature Planning stages `plan` and `level-2` (the same
`_run_feature_planning` call, [ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
§3b / [ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
§1), admitting **all eight personas, each restricted to their own kinds** — which is the owner's
ruling, not a floodgate: a planning question to `qa_test_owner` can only ever be a
`test_adequacy` question, never a scope or product-intent one. The producer inventory for every
other stage, recorded so no later session re-derives it:

| Stage / gate | Producing agent call on the human path? | Hook point today? | Row |
|---|---|---|---|
| `plan` / `level-2` (feature_spec stage) | Yes — Feature Planning's class-A call (`_run_feature_planning`) | **Yes** — the `needs_clarification` branch (`plan_build.py:435`) → `_submit` → `submit_plan` → `_open_planning_question_gates` | **live** |
| `test_coverage` | No — `test_plan` is a regex (`plan_build.py:75`); the QA agent is Session 3's spec | No | **reserved** — Session 3's spec adds it (`qa_test_owner: test_adequacy`, `tech_lead: technical`); nothing here waits on it |
| `ux_intent` | No — opened deterministically from level-1 approval (`_open_persona_gate`) | No | reserved — a row lands with a spec that names a producer |
| `security_review` | No — same shape as `ux_intent` ([ADR 0109](0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §1) | No | reserved |
| `feature_scope` (intake + closing go/no-go) | No — deterministic open, no producing call ([ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) §1's own inventory) | No | reserved |
| `build` (the diff / `ui_review` / `feature_build_pr` stages) | Yes — but `cmd_build` has no asking moment; the build runs in the developer's Claude Code ([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)) | No | reserved — recorded as such, not fixed here |
| `level_1_decision` | **Excluded** — LLM-free by decision ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1/§2) | — | **never** — a question to a level-1 signer is not this mechanism; open attempts 422 by absence |

A stage with no row refuses at open (§3) — adding a row later is a one-line edit in one module.

### 3. Enforcement: the tag is per question; open time validates; model slips degrade, wiring bugs are 422

The producer emits the kind **with** the persona, one tag: `- [persona|kind] question` (e.g.
`- [product_manager|product_intent] Should checkout support guest mode?`). Three enforcement
points, each with its own failure mode:

- **Import time** (§2's invariants) catches a bad *table* — fail loudly at load.
- **Parse time** catches a *model slip*: a tag whose persona or kind is out of vocabulary
  degrades exactly as ADR 0108 VD3 built — the question is kept, its persona (and kind) unset,
  a warning logged; nothing is dropped. A question with an unset persona keeps today's
  assignment fallback chain (no kind known → nothing to narrow with).
- **Open time** catches a *wiring bug*: a question whose persona and kind are both in
  vocabulary but whose `(stage, persona, kind)` triple is not admitted by the stage's row —
  including any pair the table's invariants forbid — raises **422** and no gate opens. The run
  surfaces the failure exactly as any other `submit_plan` refusal does today
  (`plan_build.py`'s submit error path: the run finishes non-zero with the reason printed).
  It is never a silent mis-route.

A question whose persona degrades to unset but whose kind survived keeps a narrowed fallback:
the chain picks a claimed assignee among the **kind's owners** at that stage (still ending in
unassigned → org-admin substitute, [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
§5) — so a degraded `business_rule` question can never fall through to QE any more than an
explicit one could. Kind-less questions keep the full existing chain.

Options on a question are unchanged: only where the agent is genuinely asking
([ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§2), never preselected. One approval per distinct persona present, never per question and never
one for all (ADR 0108 §1 unchanged).

### 4. Question identity: stage + persona + normalized text

[ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
§3's cross-dossier linking generalises with one widening: "identical" is now **the producing
stage + target persona + normalized question text** (`_normalize_question_text` unchanged).
Stage joins the identity because questions can now exist at more than one stage — text and
persona alone could cross-link two different stages' questions. Linking stays owned by the one
open-time helper (the generalised `_open_planning_question_gates` — still the only place a
question gate opens), with the same conservative full-group match, linked rows never serving as
link targets, and `resolved_via` pointing at the source. A miss just asks again — today's
behaviour, and cheap.

### 5. The vocabulary has one home: the routing table

`QUESTION_PERSONA_VOCABULARY` dies as an independent constant. The single authored source is
`GATE_QUESTION_ROUTING` in **`agent_monitoring/personas.py`**, next to `PERSONAS` — that module
is already the runtime home every persona list derives from (`personas.md`'s founding rule:
one edit here, every runtime list picks it up), and the import direction already runs
`agent_core → agent_monitoring.personas` (`product_understanding.py:14`), so both consumers —
the producer's parser (`feature_planning.py`) and the open-time check (`_helpers.py`) — import
the same constant. The kind vocabulary, the per-kind owner map, and the derived
technical/business sets live in the same module. `feature_planning.py`'s prompt prose names no
persona or kind literally; its vocabulary text is rendered from the module via
`scripts/render_agent_rules.py` ([ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md))
so the prompt cannot drift from the table either. The parser's import of the vocabulary and the
prompt's rendering of it are the only two readers; there is no third copy.

### 6. UI: the existing card thread generalises; what changes is that its trigger stops being the type name

The thread itself — questions with options (never preselected), the round number, one answer
field per question, approve disabled until every answer is filled, recycle hidden, the reject
reason becoming the answer of record — generalises unchanged. Two type-keyed branches become
data-driven: `Approvals.tsx`'s `isPlanningQuestion` (line 256) becomes "this approval carries a
question thread", keyed on the presence of `questions` in `patch_data`; and the headline copy
(`copy.ts:103`, "There's a question before planning can finish") gains per-stage variants. One
card for every viewer, never varied by the viewer's persona
([ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§4). **No new modal** — nothing the card cannot express was found.

## Rejected alternatives

- **A second approval type (`gate_question` as a new type value).** Rejected — §1: a second
  resolve path, a second set of verb special-cases, a second UI thread key, and a data
  migration, to buy a name. N10's parallel-mechanism rule applies to approval types too.
- **A rename migration (`planning_question` → `gate_question` on existing rows).** Rejected —
  §1: pure churn across three db backends, the helper layer, the SPA and the tests, zero
  behaviour change, one of the session's migration slots spent on a string.
- **Full-roster asking without kinds** (any persona may be asked anything at a live stage).
  Rejected — the owner's ruling: "every persona will have their types of questions — no
  generalisation". A QA owner's queue is for test-adequacy questions, not whatever the producer
  minded asking; the kind tag is what makes that enforceable rather than aspirational.
- **Persona-implied technicalness only (prompt discipline, no kind tag).** Rejected by the
  owner: "never land" is a machine guarantee, and the routing row plus per-question kind is
  what checks it — prompt rules teach, they do not enforce.
- **Deriving the kind with a second model call at open time.** Rejected: it adds a model call
  to a path that has none, and the producing agent — which knows why it is asking — tags for
  free (the same reasoning ADR 0108's rejected alternative "let Product Understanding route the
  questions" refused).
- **Keying the routing table on the resolved approval type** (`feature_spec`, `test_coverage`…)
  instead of the producing stage. Rejected: the §03 `feature_spec` gate no longer opens
  ([ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
  §1) while its producer asks happily — the stage is what exists at the moment of asking.
- **Pre-writing routing rows for every future producer.** Rejected: speculative rows naming
  personas no spec has yet given a producer are invented contract (N11's smell in data form);
  rows land with the spec that names the producer, and absence refuses loudly until then.

## Consequences

- **`agent_monitoring/personas.py` gains the routing constants** (`GATE_QUESTION_ROUTING`,
  `QUESTION_KIND_OWNERS`, `TECHNICAL_PERSONAS`, the import-time validation) — the module is the
  one home; `map/`'s public-surface rows move with the build.
- **`FeaturePlanningAgent`'s prompt and parser gain the kind tag** (`[persona|kind]`), rendered
  from the module (ADR 0106); out-of-vocabulary slips degrade, never drop.
- **`_open_planning_question_gates` validates at open** and writes a `stage` key onto the
  question payload (absent = `plan`, the only producer today, so no backfill).
- **The SPA's two type-keyed branches become data-driven**; copy gains per-stage variants; the
  thread, verbs and one-card-for-every-viewer rule are untouched.
- **`hitl-decision-model.md` rows 2/3 gain their kind-tag wording**, and `personas.md` gains a
  line naming the routing table as the machine-checked transcription of its roster — both move
  with the build, not in this ADR's wake silently.
- **Auto coverage is untouched here** — its refusal rule when a question is pending is
  [ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md)'s
  decision, not this one.
