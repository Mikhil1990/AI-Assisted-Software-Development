# Block: Product Understanding Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/product_understanding.py`.*

## Purpose

The repo knowledge substrate every other agent reads. It answers "what does this diff touch, what
else depends on it, what rules govern it, and how connected is it?" — **without calling an LLM.**

One method on the same agent, **not** on that pipeline path, is the exception: `compute_required_personas`
(unit D10, [ADR 0100](../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§1) makes class-A LLM calls — **two, run at the same time since [ADR 0249](../../decisions/0249-the-request-opening-call-is-two-parallel-calls-and-a-long-model-call-gets-a-read-timeout-that-fits-its-output.md)**: call A writes the personas, constraints, UX intent, stage path and kind suggestion (a failure sets `suggestion_error` plus those parts' errors); call B writes the brief and the terms (a failure sets `brief_error`/`terms_error`); the other call's parts still land; both share one static system prefix — to propose *which personas a proposed feature needs as reviewers*
— from **documents only** (feature description + product profile + mirrored docs + repo profile + the product's connected repos as `owner/name` — the brief's `touches.repos` may only name one of those, spec phase-b/90 — plus,
since unit D15 ([ADR 0104](../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§2/§3, spec [phase-d/23](../../constitution/specs/phase-d/23-the-work-request-and-its-kind/spec-plan.md)
`tasks/03`), the requester's own `work_kind`/`request_text` — both optional, a **seed** for the
prompt never a rule: it is told what a kind *is*, never what each kind *implies*, so there is no
kind→persona lookup table anywhere in the module), never a diff or the codebase map. It is
over-inclusive by construction and it **applies nothing**: the set is returned for the level-1
dispatch payload, where the level-1 signer ratifies it — the Product Manager alone since
[ADR 0151](../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1 (unit D15 had widened it from the architect to any ONE of
`architect｜product_manager｜tech_lead`), plus the org-admin substitute
([`tasks/06`](../../constitution/specs/phase-d/19-typed-handoff-packets/tasks/06-level-1-ratification-and-conditional-persona-gates.md),
[`tasks/03`](../../constitution/specs/phase-d/23-the-work-request-and-its-kind/tasks/03-the-kind-seeds-the-computation-and-level-1-widens.md)).
The deterministic substrate below is untouched.

## Trigger

Runs first in every pipeline. Also reachable standalone as `agent-cli context` (JSON, no LLM) and
`agent-cli plan-context` (scoped to a feature request instead of a diff).

## Inputs

| Input | Source |
|---|---|
| Modified file list | `ContextBus.modified_files`, from `git_context.resolve_impact_diff()` |
| `codebase-map.json` | Built from the `codebase-memory-mcp` graph by `agent_core/context/codebase_map_project.py` (ADR 0010; relocated from `scripts/` per ADR 0056 §5, with a CLI shim kept at `scripts/codebase_memory_to_codebase_map.py`) |
| `constitution/product/product-rules.md` | `ProductRules` |
| `constitution/docs/*.md` | Synced from Confluence/Notion by `agent-cli sync-docs` |

## Output — `ContextBus.product_understanding`

`ProductUnderstandingContext`: `modified_files`, `related_files`, `edges`, `endpoints`, `entities`,
`rules`, `synced_docs`, `blast_radius_score`, `edges_omitted`.

`edges`/`endpoints`/`entities` are the **one-hop** projection, `related_files` the **two-hop** walk
([ADR 0121](../../decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md));
`edges_omitted` is how many incident edges the 400-edge cap dropped (`0` = the list is complete).
`render_for_prompt()` is what the four agent prompts carry — edges and endpoints as tab-separated
tables, everything else JSON; `agent-cli context` / `plan-context` and `run_pu.py` keep emitting JSON.

`compute_required_personas` (unit D10) does **not** write the bus in `tasks/05` — it returns
`{required_personas: [{persona, reason, confidence_note}], over_inclusive: bool, over_inclusive_note}`.
The `ProductUnderstandingContext` fields `required_personas` / `required_personas_over_inclusive` /
`required_personas_note` exist for a caller to populate. **Unit D10 `tasks/06`:** `cmd_open_dossier`
is that caller — it invokes `compute_required_personas` (best-effort; a missing model leaves an empty
set) and stores the result on the dossier under `claims_json.__dossier_meta__.required_personas`;
`api_open_level_1_decision` (LLM-free, hosted) merges it into the level-1 dispatch, and
`_approve_level_1_decision` opens one persona gate per persona the eligible signer ratifies — the only
place a dossier persona gate opens. Vocabulary: `DOSSIER_PERSONAS` (`ux_designer` joined it in
`tasks/06`, `security_compliance` in unit D15 `tasks/01`) + `sre_ops`; a returned value outside it is
dropped with a logged warning. An empty list is a legal answer (a dependency bump may need nobody)
and still reaches close via the go/no-go.

## Algorithm

1. Normalize modified paths against the map.
2. Walk dependency edges to `related_files` — **two hops**, the co-failure reach the score is
   computed from.
3. Attach the graph detail for the prompt from the **one-hop** neighbourhood only, not from step 2's
   set ([ADR 0121](../../decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)):
   the endpoints/entities those files define, plus the edges incident to them — nearest to the diff
   first, capped at `PAYLOAD_EDGE_LIMIT` (400), with the overflow counted in `edges_omitted`. At two
   hops this attached 96% of the whole map for a one-file change, so it scoped nothing. **The two
   depths are deliberately different**: step 5's numbers must not move, and step 3 is what a prompt
   pays for.
4. Select matching product rules.
5. `_compute_blast_radius_score()` — **deterministic**:
   - `blast_radius` = count of reachable related files (co-failure reach) — **the two-hop set from
     step 2, unchanged by ADR 0121's narrowing of the prompt payload**, because it feeds
     `--require-patch-approval-if-blast-radius-exceeds` and the RICE impact input.
   - `severity_score` = highest whole-map degree (in+out) among modified files (impact-if-it-fails).
   - `severity_label` = bucketed 🔴/🟡/🟢 at degree thresholds `_SEVERITY_HIGH_DEGREE = 10` /
     `_SEVERITY_MEDIUM_DEGREE = 3` — module constants, deliberately one place to tune.
   - `keystones_touched` = modified/related files that are whole-map hubs.
   - `confidence_notes` = **blind spots** — files the graph has no data for. This is the agent
     stating what it doesn't know, and it is the input a persona needs most when judging whether to
     trust a score.
6. `_load_synced_docs()` lists relevant `constitution/docs/*.md`, narrowed via
   `context/docs_bridge.py` when the index exists.

## HITL

Produces no approval of its own. Everything a persona later decides on is downstream of the numbers
this block computes — which is exactly why they must stay LLM-free
([ADR 0006](../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)).

`compute_required_personas` does not break that rule: it produces no number and no approval, and its
output is a *proposal* the architect adds to, removes from, or rejects at the level-1 gate before any
persona gate opens ([ADR 0100](../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§3 — the pass never self-applies). A human always disposes.

## Known gaps

- Synced docs are listed unfiltered unless the docs-bridge index has been built (`agent-cli index-docs`).
- The severity thresholds are global constants, not per-repo calibrated — a small repo and a
  monorepo are scored on the same degree scale.
- `codebase-map.json` is a build artifact; nothing detects that it has gone stale relative to `HEAD`.
