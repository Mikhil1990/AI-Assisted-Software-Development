# Spec Plan: Signers see what they decide — a sign-off shows its artifact, about this feature, as it stands now

**Status:** `built` · 2026-09-25 · units U24–U30 · all four grouped sessions built (A → B → C → D), pytest 689 passed/12 skipped throughout, no migration · two items remain for the owner alone (the app.vyomgrid.com close-out demo and acceptance, §9) — see the 2026-09-25 Session D entry in `docs/status/phase-b-implementation-log.md`
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Units:** U24–U30 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:**
`frontend-ux` (session A also touches `agent-context`)
**Request:** [03 — Signers see what they decide](../../../requests/03-signers-see-what-they-decide/request.md)
· [contract.md](../../../requests/03-signers-see-what-they-decide/contract.md) — decisions C1–C9
**Governing ADRs:** [0212](../../../../decisions/0212-a-sign-off-shows-what-that-gate-decides-in-the-words-of-its-owner-a-gate-with-nothing-to-show-cannot-be-approved.md),
[0213](../../../../decisions/0213-a-dossier-is-about-one-feature-product-information-appears-on-it-only-under-its-own-labelled-heading.md),
[0214](../../../../decisions/0214-what-a-signer-sees-is-the-artifact-as-it-stands-now-currency-comes-from-re-producing-never-from-summarising-at-render.md).
**Read all three ADRs in full before any session** — every task below cites the section it builds.

---

## Why this spec exists

Read against the code on 2026-09-25 (request 03's evidence.md): `security_review` shows one static
sentence; `ux_intent`, `policy_guardrail`, `profile_ratification`, `pr_review` and `feature_build_pr`
have no card branch at all; the §12 card shows the product glossary and nothing about the feature,
still captioned by a comment ADR 0213 supersedes; no gate refuses Approve when its producer never
ran; `test_coverage`/`ui_review`/`feature_spec_build` freeze their evidence at gate-open instead of
pointing at it; and the §11/§12 ratify route stores only the string `"ratified"` — no version, no
signer. ADRs 0212–0214 closed the three product-shape rulings; this spec is what builds them.

## Decisions Required Before Implementation

All decisions for this spec were closed in [request 03's contract](../../../requests/03-signers-see-what-they-decide/contract.md)
(C1–C9) and ADRs 0212–0214. **No open rows.**

## Verified Decisions

Restated from the contract, grouped by the session that implements them.

| # | Decision | Session |
|---|---|---|
| **VD1** | `ProductUnderstandingAgent.compute_required_personas` (`agent_core/agents/product_understanding.py:456`) gains three independently-parsed output halves beside the existing `required_personas`/`brief`: `terms`, `constraints`, `ux_intent` — each a list of `{text or term, meaning?, source}`. An entry with no `source` is dropped at parse (ADR 0208 §2's rule, contract C4). `dossier.py::_compute_and_store_required_personas` (`:288-332`) stores each under its own key in dossier meta via the existing `merge_dossier_meta` calls. | A |
| **VD2** | Feature Planning's Format B (`agent_core/agents/feature_planning.py`) gains matching optional headings — `## Terms`, `## Constraints`, `## UX intent` — parsed the way `_parse_risks` parses `## Risks` (`:208-231`), carried onto `FeaturePlanResult`. `plan_build.py`'s `feature_spec_payload` (`:475-503`) gains the three keys, omitted (never `[]`/`""`) when empty — same optional-key pattern already used for `risks`/`plain_summary`. | A |
| **VD3** | §12 leads with the terms this feature uses: spec-layer `terms` (from the admitted `feature_spec` packet) over intake-layer `terms` (from dossier meta), never merged; a matching product-glossary entry renders under its own product heading ("From the product's §12 — version N", `artifact.source`/`version`, `types.ts:629`) with a link; the full glossary is never rendered on the card (ADR 0213 §2). The stale comment at `Dossier.tsx:805-806` ("§12 keeps the single product-scoped artifact") is deleted (contract C9). | A |
| **VD4** | Every §11/§12 ratify (`api_ratify_dossier_section`, `_app.py:5267-5310`) keeps writing `sections[section]="ratified"` unchanged, and in the **same write** merges a sibling map `section_signatures: {"11"|"12": {artifact_kind, artifact_id, version, signed_by, signed_at}}` into dossier meta via `merge_dossier_meta` — no new table, no migration (ADR 0212 §4, contract C5). | A |
| **VD5** | `constraints` (Security's non-negotiable rules) and `ux_intent` (UX's intended look/behaviour) ride into their gates as `extra_patch_data` on `_open_persona_gate` (`_helpers.py:4373-4396`), the same mechanism `test_coverage`'s `build_evidence`/`test_plan` already use — read from dossier meta at the moment the gate opens. | B |
| **VD6** | `security_review`'s card (`Approvals.tsx:1038-1042`) renders the constraints list with sources, replacing the static sentence; `ux_intent` gains a card branch rendering the intent list; `policy_guardrail` gains a card branch rendering its already-stored candidate (rule text, category, rationale, files — render only, no producer change); `profile_ratification` gains a card branch rendering the answers named by its stored `target_versions` (render only). Every one of the four shows ADR 0187 §3's empty state (who produces it, a link) when empty — never a blank card (ADR 0212 §1). | B |
| **VD7** | One shared check added once, at the top of `approve_approval` (`_helpers.py:5243`, after the `status != "pending"` check, before dispatch): for every gate type except `level_1_decision` and the "as today" row (`cloud_change`, `seam_change`, `drift_check`, `planning_question`, `code_correction_patch`), an empty artifact raises `ValueError("nothing to approve yet — <producer> produces it")`, which the existing `except ValueError: raise HTTPException(409, ...)` wrapper at the route (`_app.py:4251`) already turns into the 409 ADR 0212 §3 requires. Session B wires this for `security_review`/`ux_intent`/`policy_guardrail`/`profile_ratification`; session D extends the same shared check with a currency (stale-version) branch for the attach-once gates. Send back / Reject are never touched by this check (contract C1/C7). | B |
| **VD8** | `pr_review` and `feature_build_pr` cards render their already-stored evidence (the Model B review report; the merge-gate ledger, diff summary, `ui_review` outcome) — render only (ADR 0212 §1). `approval-model.md` § Rules for adding a gate gains rule 7, quoting ADR 0212 §1's table verbatim (contract C8/U27). | C |
| **VD9** | Every dossier card showing product-scoped content (§01, §11, §12) renders it under its own product heading naming it as the product's, from `artifact.source`/`version` (`types.ts:629`), with a link to Product — never interleaved with feature content under one heading (ADR 0213 §1, contract C8/U29). | C |
| **VD10** | A gate points at its artifact (kind, id, version at open) rather than copying it; the card reads the artifact's **current** stored version through that pointer. Pointer shape: `patch_data.artifact_refs: [{kind, id, version}]`; version = the artifact's stored version, or a sha256 content hash where it has none. Applies to `test_coverage`, `ui_review`, `feature_spec_build`, and the §03 card's binding to the `feature_spec` packet version a pending gate was opened against (ADR 0214 §1, contract C6). | D |
| **VD11** | When the pointed-at artifact has moved, the card leads "changed since this sign-off was asked: vN → vM" with the current artifact beneath. The approve body carries the `artifact_refs` version the signer was shown; the shared 409 check (VD7) gains a second branch: a stale version raises the same `ValueError`→409 shape, worded "it changed — look again" (ADR 0214 §3). No gate is withdrawn. | D |
| **VD12** | A staleness-reopened §11 sign-off (`staleness.py::recompute_section_staleness`, today only attaching `_substitute_flag`) shares the same attach step the hand-opened path already uses (`_app.py::api_open_section_ratification:2733-2745`, the reliability-digest attach) — one function, called from both places — so the reliability digest is never dropped on a system re-open (ADR 0214 §4). | D |
| **VD13** | "What earlier steps learned" and the feature brief render on every request-bound gate card, including `ux_intent`/`security_review`, labelled as unsigned context, set apart from the signed artifact above them (ADR 0214 §5). §12/§10 empty states name who produces the missing artifact and link there (ADR 0187 §3's pattern, applied to the two sections that still lack it). | D |
| **VD14** | No migration anywhere in this spec. Every new field rides an existing JSON column (`patch_data`, dossier meta) already read/written by the functions each session touches. | A–D |

## Out of scope — stop and say so if a diff reaches these

- Render-time summarisation, persona-keyed layouts, writing feature content into product baselines
  (ADR 0212 §2/§3 rejected alternatives, ADR 0213 §3).
- Staleness enforcement or timeouts — ADR 0039 stands; only a signature over nothing (VD7) or over an
  old version (VD11) is refused. Nothing blocks, times out, or delays the sequence.
- `cloud_change`, `seam_change`, `drift_check`, `planning_question`, `code_correction_patch` cards —
  already meet ADR 0212 §1's rule; do not touch them.
- `SIGNOFF_STEPS`, the default sign-off order, or when a gate opens (`_helpers.py:1417-1441`) — only
  what a gate shows and whether Approve is offered on it.
- Tests — none added unless the user asks (K7).

## Review Notes — the regressions a naive reading passes

1. **Four independent LLM output halves per producer call (Session A/B), never one shared
   try/except.** `terms`, `constraints`, `ux_intent` and the pre-existing `brief` must each fail
   without discarding the others — the pattern `brief`/`brief_error` already establishes
   (`product_understanding.py:566-620`ish) is copied three more times, not refactored into one.
2. **An entry with no `source` is dropped, never defaulted** to "new to this product" — the model
   must say where a term/constraint/intent line came from.
3. **VD4's signature write is in the same call as the existing `"ratified"` flip**, never a second
   write — a signature recorded without the section flipping (or the reverse) is the exact bug ADR
   0212 §4 exists to prevent.
4. **VD7's empty-gate check sits only in the approve path**, never in a shared resolve path that also
   serves reject/send-back — those stay available on an empty gate (contract C1).
5. **VD10's pointer is read, never copied, at render** — the "version at open" record is kept only as
   history; the card always reads the artifact's current stored version through the pointer (ADR
   0214 §2). No model call is added at render.
6. **VD11 never withdraws a gate.** A stale artifact changes what the card says and what the approve
   route checks — it never reopens, requeues, or creates a second gate (unlike `section_ratification`
   staleness propagation, which this spec explicitly does not widen further).
7. **A pending gate opened before this spec shipped** has no `constraints`/`ux_intent`/pointer in its
   `patch_data` — every new render branch treats a missing key as the empty state, never a crash, and
   VD7's check correctly 409s an approve on it (intended: ADR 0212 §3 makes no exception for old gates).
8. **Both backends** wherever a session touches `merge_dossier_meta` or an approval-creation function
   — confirm whether the touched helper is already backend-agnostic before assuming a second copy.
9. **No product baseline text or `input_digest` moves** anywhere in this spec — every session reads
   product-scoped content, never writes to it (ADR 0213 §3).

## Start here

**Four grouped sessions, in order — A → B → C → D.** Each session's task files are verified in full
before the next session starts; **no migration in any session**, so the one-migration limit holds
trivially throughout. Session B depends on session A having shipped (it extends the same two
producer calls); session D depends on sessions B and C (it reuses VD7's shared check and needs the
card branches session B/C already render). **Tests:** K7 — add none unless the user asks; run the
existing suite and verify with scratch scripts each session.

| Session | Unit(s) | Task files | Stream | Touches |
|---|---|---|---|---|
| **A** | U24 | [tasks/01](tasks/01-terms-and-signatures.md), [tasks/02](tasks/02-section-12-card.md) | `agent-context` → `frontend-ux` | `agent_core/agents/product_understanding.py`, `agent_core/cli/dossier.py`, `agent_core/agents/feature_planning.py`, `agent_core/cli/plan_build.py`, `agent_monitoring/api/_app.py`, `agent_monitoring/frontend/src/pages/Dossier.tsx`, `types.ts` |
| **B** | U25 | [tasks/03](tasks/03-producers-and-refusal.md), [tasks/04](tasks/04-four-cards.md) | `agent-context` → `frontend-ux` | `agent_core/agents/product_understanding.py`, `agent_core/cli/dossier.py`, `agent_core/agents/feature_planning.py`, `agent_core/cli/plan_build.py`, `agent_monitoring/api/_helpers.py`, `agent_monitoring/frontend/src/pages/Approvals.tsx` |
| **C** | U26, U27, U29 | [tasks/05](tasks/05-pr-evidence-and-rule.md), [tasks/06](tasks/06-product-headings.md) | `frontend-ux` | `Approvals.tsx`, `docs/product/approval-model.md`, `Dossier.tsx` |
| **D** | U28, U30 | [tasks/07](tasks/07-currency-pointer.md), [tasks/08](tasks/08-reopen-and-context.md) | `frontend-ux` | `agent_monitoring/api/_helpers.py`, `agent_monitoring/api/_app.py`, `agent_monitoring/staleness.py`, `Dossier.tsx`, `Approvals.tsx` |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before session A's
first edit, and again before each later session (a prior session moves the count). Last recorded in
CLAUDE.md §8: **691 passed**; if yours differs, say so before starting.

**Close-out demo (contract Step 14):** once session D is done, walk request 03's Scenario on
app.vyomgrid.com — one real feature request, every persona sign-off in ADR 0212 §1's table, in the
three cases the request names (artifact-less at open, artifact changes mid-pending, product block on
the card). The owner ticks it accepted; tests never close this request.
