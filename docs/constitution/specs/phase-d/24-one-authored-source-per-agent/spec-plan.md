# Spec Plan: One authored source per agent — the two execution paths reason from the same rules and report the same provenance

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D14 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** [phase-d/20](../20-mandatory-packet-inputs/spec-plan.md) / D11 and [phase-d/22](../22-the-admission-boundary-reaches-every-gate/spec-plan.md) / D13 — **both built.** The native path must already reach `admit-packet` before it can report what it admitted against.
**Governing ADRs:** [0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) (the rules) and [0107](../../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) (the provenance). **Read both in full before writing anything.**
**Status:** `built` · 2026-09-07 · unit D14 · stream `agent-context` · **A (`tasks/01`+`02`) built & verified 2026-09-07; B (`tasks/03`) built & verified 2026-09-07 — unit D14 complete, all three task files built.** pytest **653 passed, 12 skipped** (unchanged across both sessions; no new tests, K7). Three task files across two sessions (**A**: `01`+`02` — the shared rules block, the renderer and its drift check, then the other three agents; **B**: `03` — the provenance join). **Exactly one migration in the whole spec** (`0048`, in `tasks/03`). ADRs [0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) (an agent's behavioural rules are authored once in the agent module and rendered into every execution path; a skill file may not author agent behaviour) + [0107](../../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) (a native run carries the dossier and packet it was admitted against; the in-chat confirmation stays a confirmation); VD1–VD10. Closes the "two execution models under one agent name" problem named by [ADR 0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) §3 and deferred by [ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §8 — **both models stay; the rules are authored once and rendered**, with the drift already verified real (four pairs, 2026-09-07). Session B also closed a gap the task file assumed did not exist: `feature-planning` had no `report-run` call at all before this session (disclosed, [phase-d impl-log](../../../../status/phase-d-implementation-log.md) 2026-09-07 session-B entry) — it now has one, so the provenance join is reachable for that skill too. Not exercised against the live hosted app — every criterion ran against a local `TestClient`/`uvicorn` instance and a scratch database ([phase-d impl-log](../../../../status/phase-d-implementation-log.md) 2026-09-07 session-B entry).

---

## Start here

- **What this delivers, in one sentence:** an agent's behavioural rules are written in exactly one
  place and machine-rendered into the plugin's skill files with a drift check, and a run started from
  the plugin carries the dossier and packet it was admitted against — so the same-named agent behaves
  the same through either door, and the hosted app can say what ran against a work request.

- **The defect this closes, named exactly** (verified 2026-09-07): four loop agents carry their rules
  twice — as `DEFAULT_SYSTEM_PROMPT` in `agent_core/agents/*.py`, and as a hand-typed block quote in
  `claude_plugin/skills/*/SKILL.md`. The copies have drifted, one day old:

  | Pair | Rules present on the subprocess path and absent from the native one |
  |---|---|
  | `change_impact` | stack-agnostic; repo-profile-wins |
  | `code_correction` | stack-agnostic; repo-profile-wins |
  | `feature_build` | *"the Task File is an approved, ratified plan — implement it as written; do not re-plan, re-scope, or substitute"*; stack-agnostic; the widened refuse-if-unimplementable escape hatch |
  | `feature_planning` | **all of them — there is no quote at all.** Including *"scope is settled before you are called… ask about **how**, never **whether**"*. Step 2 currently invites the *whether* question that rule forbids |

  Plus: `agent-cli report-run` discards the `--packet-id` / `--dossier-id` the skill admitted against at
  Step 0, and `runs` has no column to hold them, so every interactive run is an unjoinable row.

- **Session grouping** (CLAUDE.md §2 — this grouping **is** the session unit):

  | Session | Task files | Why grouped |
  |---|---|---|
  | **A** | `01` + `02` | `01` builds the renderer and proves it end-to-end on one agent; `02` is its mechanical application to the other three. Splitting them strands a renderer with one consumer. **No migration.** `02` may not start until every criterion of `01` is verified. |
  | **B** | `03` | The one migration, a public CLI surface change, a hosted contract change and a plugin bump. Its own session by the one-migration rule. |

- **Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest` → **653 passed, 12
  skipped** at Mode A close (2026-09-07). If yours differs, say so before starting.

- **Do not add tests** (K7) unless asked. Both sessions' criteria are command- and grep-shaped by
  design, the same way `phase-d/20` `tasks/03`'s were.

### Task map, in dependency order

| # | Task file | Session | Delivers |
|---|---|---|---|
| 01 | [the shared rules block and the renderer](tasks/01-the-shared-rules-block-and-the-renderer.md) | A | `SHARED_RULES` factored out of one agent; `scripts/render_agent_rules.py --write｜--check`; the generated block in one `SKILL.md`; the Stop hook wired |
| 02 | [the other three agents, and feature-planning gains rules it never had](tasks/02-the-other-three-agents.md) | A | The remaining three pairs rendered; the completeness assertion; plugin bump + packaging entry |
| 03 | [a native run carries its admission provenance](tasks/03-the-native-run-carries-its-provenance.md) | B | Migration `0048`; `report-run --dossier-id/--packet-id`; ingest + read models; the four skills' Step 5 |

---

## Verified Decisions

Every row in *Decisions Required Before Implementation* was closed in the Mode A session of
2026-09-07 and is restated here. **A task file states these; it never re-opens one.**

- ~~**D1. Which execution model is the target?**~~ **VD1 — both stay; the rules are authored once and
  rendered.** Neither path is retired: the native path reasons with the caller's conversation in
  context, the subprocess path runs unattended, and each constraint is real. The duplication of
  *behaviour* is removed without collapsing the execution models.
  [ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) §1.
  *Rejected: native-wins (collides with ADR 0031, leaves CI with no worker); subprocess-wins (degrades
  the surface customers use); a lint over two hand-written copies (not one source, and cannot fix
  `feature_planning`, which has nothing to compare).*

- ~~**D2. Where is the single source, and what exactly is shared?**~~ **VD2 — a delimited
  `SHARED_RULES` block in the agent module; the *rules* are shared, the *mechanics* are not.** The
  agent module is the source because it is what executes and where `prompt_dir` already resolves.
  Output mechanics (the fenced ` ```diff ` block and exact `##` headings the subprocess parser needs;
  the native path's Write-tool file paths) stay outside the block on each side.
  [ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) §2/§4.
  *Rejected: a neutral Markdown file both sides render from — the 2026-09-07 session deleted exactly
  such a layer (`agent_core/prompts/{change_impact,code_correction}/`) for shadowing the in-module
  default and silently dropping `{{PAST_INCIDENTS}}`.*

- ~~**D3. How strict is the rendered copy?**~~ **VD3 — byte-identical, checked by plain string
  equality; the JSON field names move out.** `product_understanding` / `modified_files` /
  `past_incidents` are plumbing, not rules; they move to the skill file's own prose outside the
  generated block. Fidelity is traded for a check nobody can argue with and that cannot quietly stop
  working.
  [ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) §4.
  *Rejected: per-path substitutions — a template engine for prompts is a second thing to keep correct.*

- ~~**D4. Generated, or merely checked?**~~ **VD4 — generated.** `feature_planning` is the proof: a
  check alone would pass a file that is missing four rules, because it has no quote to compare.
  **No behavioural rule for a loop agent may exist only in `claude_plugin/`.**
  [ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) §3/§5.

- ~~**D5. Which agents are in scope?**~~ **VD5 — exactly the four loop agents that reason natively:**
  `change_impact`, `code_correction`, `feature_planning`, `feature_build`. Closed from repository
  evidence, not asked: the other five skills (`product-understanding`, `incident-learning`,
  `infrastructure`, `devops`, `sre`) carry **zero** quoted rule lines and shell to subprocess commands,
  so they have no second copy to converge. **`feature-planning` is in scope despite having no quote** —
  absence is the more severe case, not an exemption.

- ~~**D6. What happens to ADR 0069's routing classes?**~~ **VD6 — nothing.** The subprocess path
  composes its prompt from the same constant it always did; the native path makes no `LLMClient` call
  to route. No workload class changes.
  [ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) §6.

- ~~**D7. Does ADR 0031's tool-agnosticism survive?**~~ **VD7 — it is strengthened.** The authored
  artifact is tool-neutral prose in `agent_core/`; a second coding tool becomes a second *rendering
  target*, not a re-typing. Today three rules exist only inside a Claude-Code-specific file; after this,
  none do.
  [ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) §6.

- ~~**D8. How does the plugin reach the fail-closed admission check?**~~ **VD8 — it already does; this
  spec does not touch it.** Closed by ADR 0101 §3 and **built**: `agent-cli admit-packet` (D11
  `tasks/03`, 2026-09-06) is the convergence point, one `require_admitted_packet`, byte-identical
  refusal from either door; D13 closed the four deferred consumers and the ratified-set-conditional
  admission (`admit-packet --dossier-id`). The D11 Status line's *"the native path carries no
  ratified-set context"* caveat is **obsolete**. **Re-implementing any part of this is out of scope and
  would be a second copy of the one validation function.**

- ~~**D9. How do the two ends' outputs line up — packets, approvals, `report-run`?**~~
  **VD9 — the run carries the ids it already admitted against; the chat confirmation stays a
  confirmation.** `report-run` gains optional `--dossier-id` / `--packet-id`, both optional so
  reporting stays fail-open (ADR 0044) and the dossier-less skills keep working. The native path does
  **not** open the subprocess path's DB approval: ADR 0094 §7 caps mandatory stops at two, and what
  ratifies is the packet, signed before Step 0 let the run start. A knowingly accepted asymmetry.
  [ADR 0107](../../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) §1–§3.
  *Rejected: required `--dossier-id`; server-side resolution from repo + time window (a guess, and the
  implicit-resolution shape ADR 0101 §1 already rejected); storing the ids in `context_snapshot` (a
  join key inside an opaque blob is not queryable).*

- ~~**D10. Does the work kind reach the plugin?**~~ **VD10 — no, and it must not.** The kind lives on
  the dossier (`0047_dossier_work_request`) and is joinable hosted-side once a run carries its
  `dossier_id`. A skill that read or branched on the kind would be the kind→persona/gate/stage lookup
  [ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §2 forbids, in the worst place — outside the hosted app, unversioned, per-vendor.
  [ADR 0107](../../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) §4.

---

## Review Notes

*The regressions that pass a naive reading of the success criteria. Read these before implementing,
not at review time.*

1. **A green `--check` on a block nobody generated is the headline failure.** If the renderer's
   extraction silently yields an empty or truncated rules block, `--check` compares empty to empty and
   passes. The criterion is not "check exits 0" — it is **"check exits 0 *and* the block is non-empty
   and contains the named rules"**, plus a negative control: hand-edit one rendered block, confirm
   `--check` exits non-zero and names the agent, then restore.

2. **Restructuring a prompt is not the same as preserving it.** Factoring `SHARED_RULES` out must be a
   pure re-composition: `DEFAULT_SYSTEM_PROMPT` should come out **byte-identical** to what it was
   before, or the diff must be shown and justified. `effective_prompt_hash` (ADR 0046) is computed over
   the exact string sent — a stray blank line silently re-hashes every future run of that agent. Capture
   each constant before and after and diff them.

3. **`feature-planning` is a behaviour change, not a docs change.** It gains rules it has never had,
   including *"never ask whether it should be built"*. Its existing Step 2 text — *"if the feature
   request is vague about scope… ask the user directly"* — now **contradicts** the generated block.
   Reconcile the prose; do not leave the two adjacent and disagreeing. This is the one place in
   `tasks/02` where a judgement call is required rather than a mechanical render.

4. **Optional means optional.** `tasks/03`'s two fields must be genuinely optional end to end: a
   `report-run` with neither flag, from a repo with no dossier, must behave **exactly** as today —
   accepted, spooled on failure, exit 0. Test the omitted case before the supplied one; the
   `change-impact` and `incident-learning` skills have no dossier and will exercise it in production.

5. **The provenance is reported, never trusted.** `tenant_id`, `initiated_by` and `deployment_model`
   stay server-stamped from the authenticated identity (ADR 0044 Review Note 1). Do not let a
   caller-supplied `dossier_id` become a way to write into another org's dossier — the ingest must
   verify the dossier belongs to the authenticated org, and reject with the same shape it uses today.
   A cross-org check that is merely a `WHERE` on read is not sufficient.

6. **Do not let this become the packet/approval convergence.** VD9 decided the native path does not
   open a DB approval and does not mint packets. If implementation makes that look easy, it is still
   out of scope — it is a superseding ADR, not an opportunity.

7. **Nine skills, four in scope.** `product-understanding`, `incident-learning`, `infrastructure`,
   `devops` and `sre` get **no** generated rules block in this spec (VD5) — they have no native
   reasoning step. They *do* get `tasks/03`'s Step 5 treatment only if they already call `report-run`
   and have ids to pass, which today they do not. Adding a block to them would assert a shared source
   that does not exist.
