# 0212. A sign-off shows what that gate decides, in the words of the person who owns it; a gate with nothing to show cannot be approved

**Status:** Accepted — decided 2026-09-25 (owner ruling, request [03](../constitution/requests/03-signers-see-what-they-decide/request.md)). Units **U24–U27**.
**Date:** 2026-09-25
**Stream:** `frontend-ux`
**Builds on:** [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1 (a sign control never renders without its artifact),
[ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
(the plain-language layer is written in the producing call and signed with it),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
(one owning persona per gate),
[ADR 0203](0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md)
(a question is worded for the person who answers it),
[ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
§3 (empty states name the actor and link the producer),
[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only humans ratify).
**Narrows:** [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1, second paragraph ("a rule about how a card is built, not a new gate condition") — for the one
case in §3 below. Every other part of 0113 stands.
**Keeps, and routes around:** ADR 0113 §2 (no model call between artifact and reader) and §4 (one
card for every viewer) — both unchanged; §2 below says why this rule needs neither to move.

## Context

The owner's ruling, given in reviews and never recorded until now: *a sign-off text must help the
persona make the decision on that gate; a person must never be asked to approve something the screen
does not show them, in language they understand.* ADR 0113 recorded the literal half ("show the
artifact") and ADR 0114 built the plain-language layer for two packet types. Neither was applied to
every gate.

Read against the code on 2026-09-25: `security_review` shows one static sentence
(`Approvals.tsx:1038-1042`); `ux_intent`, `policy_guardrail` and `profile_ratification` have no card
branch and show a title; `pr_review` and `feature_build_pr` show a title and a link while their
evidence sits unrendered in `patch_data`; the §12 card shows a product glossary that says nothing
about this feature (see [ADR 0213](0213-a-dossier-is-about-one-feature-product-information-appears-on-it-only-under-its-own-labelled-heading.md));
and the §11/§12 ratify route stores only `"ratified"` — no version, no signer
(`_app.py:5267-5310`).

A timing fact shapes §1: the default sign-off order is scope → UX → domain → tech lead → security →
tests (`_helpers.py::SIGNOFF_STEPS`), and Feature Planning runs only after the level-1 approval. So
the UX, Domain Expert and Security steps can go live before any spec exists. Their artifact needs a
producer that has already run by then: the open-dossier persona call
(`dossier.py::_compute_and_store_required_personas`), which already reads the request and the
product corpus.

## Decision

### 1. Every gate type names its artifact, the call that produces it, and where its plain layer comes from

This table is binding. It becomes rule 7 of
[approval-model.md § Rules for adding a gate](../product/approval-model.md): a new gate type ships
only with its row.

| Gate | Owner | Artifact on the card | Producer | Plain layer |
|---|---|---|---|---|
| `level_1_decision` | PM | the dispatch: request, kind, personas, repos | LLM-free join | the request text is already plain |
| `feature_scope` (intake / closing) | Business Stakeholder | request + feature brief; RICE at closing only ([ADR 0192](0192-the-rice-value-estimate-is-gonogo-advice-it-renders-only-at-the-closing-gonogo-never-at-intake.md)) | open-dossier / rescore | brief (unsigned) |
| `feature_spec` (legacy), `feature_spec_build` | PM / Tech Lead | the bound `feature_spec` packet ([ADR 0214](0214-what-a-signer-sees-is-the-artifact-as-it-stands-now-currency-comes-from-re-producing-never-from-summarising-at-render.md) §1) | Feature Planning class-A | `plain_summary` (ADR 0114) |
| §12 section flip | Domain Expert | the terms this feature uses ([ADR 0213](0213-a-dossier-is-about-one-feature-product-information-appears-on-it-only-under-its-own-labelled-heading.md) §2) | open-dossier persona call + Feature Planning | written in those calls |
| §11 section flip | Tech Lead | the three risk layers ([ADR 0208](0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md)) | Feature Planning + hosted QE | written in those calls |
| `test_coverage` | QA / Test Owner | the current build evidence + test plan (ADR 0214) | build run + hosted QE ([ADR 0202](0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md)) | QE `plain_summary` |
| `ux_intent` | UX Designer | **the feature's intended look and behaviour** | open-dossier persona call (intake layer) + Feature Planning (`ux_intent` payload key) | written in those calls |
| `security_review` | Security / Compliance | **the feature's non-negotiable constraints**, each with its source | open-dossier persona call (intake layer) + Feature Planning (`constraints` payload key) | written in those calls |
| `ui_review` | UX Designer | the change ([ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)), current per ADR 0214 | Feature Build | unchanged |
| `feature_build_pr` | Tech Lead | merge-gate ledger, diff summary, `ui_review` outcome — all already stored | build chain | stored text |
| `pr_review` | Tech Lead | the Model B review report already in `patch_data` | PR review agent | the report |
| `policy_guardrail` | Tech Lead | the candidate rule: text, category, rationale, implicated files | its producer, as stored | as stored |
| `profile_ratification` | PM | the product-profile answers being ratified | the interview ([ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)) | the answers |
| `section_ratification` | per section | section text, or the delta (ADR 0113 §5) | BaselineDeriver | none (ADR 0114 §5 stands) |
| `cloud_change`, `seam_change`, `drift_check`, `planning_question`, `code_correction_patch` | as today | as today — these already meet this rule | — | — |

Every entry a producer writes for these layers (a constraint, an intent line, a term) names its
source: a product section, an incident, a block, a guardrail, or "new to this feature". An entry with
no source is dropped at parse time — ADR 0208 §2's rule.

### 2. "In language they understand" is delivered by the producer, never by the renderer

The plain layer for a gate is written **in the producing call, for the gate's owning persona**.
ADR 0151 gives each gate exactly one owner, and ADR 0203 already words a question for the person who
answers it. Because the artifact is written for its one owner, every viewer can see the same card,
so ADR 0113 §4 is untouched. Because it is written in the producing call and stored, no model sits
between artifact and reader, so ADR 0113 §2 is untouched.

A gate whose producer makes no model call (the level-1 join, `profile_ratification`,
`policy_guardrail`) shows its stored text, which is already a person's or an agent's words. Nothing
is paraphrased at render to "improve" it.

### 3. A gate with nothing to show cannot be approved

There are two different absences, with two different answers:

- **The artifact exists but could not be loaded** (a failed read): ADR 0113 §1 unchanged — said
  plainly, verbs usable.
- **No artifact has been produced yet** (the producer has not run, or produced nothing): the card
  shows ADR 0187 §3's empty state (who produces it, and a link). **Approve is not offered, and the
  server refuses it (409).** Send back / Reject stay available with a reason, so the signer is never
  stuck.

This is a gate condition, and it is the one place ADR 0113 §1's "not a gate condition" is narrowed.
It enforces nothing about staleness ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
stands). It only refuses a signature over nothing.

### 4. A signature records what was signed

Every sign records the artifact kind and id, its version or content hash, the signer, and the time.
That includes the §11/§12 section flips, which today store only `"ratified"`. Where the gate has an
approvals row, this lives on that row. For the §11/§12 flips the storage shape is the spec's
decision (both backends, tenant-scoped, a migration only if the spec shows one is needed). What a
signer saw must be reconstructable from stored data alone — ADR 0114 §3's reason.

## Rejected alternatives

- **A hosted summarisation pass per card.** Rejected — ADR 0113 §2,
  [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md), ADR 0110's reason.
- **Persona-keyed layouts** ("plain for business, detail for technical"). Rejected — ADR 0113 §4;
  and unnecessary once the one owner's register is written into the artifact.
- **Keep Approve usable over an empty card, with a warning.** Rejected — it is exactly what the
  ruling forbids: being asked to approve something not shown.
- **A new agent to write security constraints or UX intent.** Rejected — the open-dossier persona
  call and Feature Planning already read the inputs (ADR 0114; ADR 0208 §2's precedent).
- **Feature Planning as the only producer.** Rejected — the UX, Domain Expert and Security steps can
  go live before planning has run, so they would open on nothing.

## Consequences

- Two optional payload keys on `feature_spec` (`constraints`, `ux_intent`), and matching output from
  the open-dossier persona call stored in dossier meta (no migration expected). Prompt changes to
  Feature Planning and Product Understanding (K9).
- New card branches for `ux_intent`, `security_review`, `policy_guardrail`, `profile_ratification`,
  `pr_review` and `feature_build_pr`. The server refuses Approve on an artifact-less gate.
- `approval-model.md` gains rule 7 (unit U27); `hitl-decision-model.md`'s rows for these gates gain
  their artifact.
