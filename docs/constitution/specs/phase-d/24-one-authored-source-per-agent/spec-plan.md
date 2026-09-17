# Spec Plan: One authored source per agent — the two execution paths reason from the same rules and report the same provenance

**Unit:** D14 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-07 · unit D14 · stream `agent-context` · **A (`tasks/01`+`02`) built & verified 2026-09-07; B (`tasks/03`) built & verified 2026-09-07 — unit D14 complete, all three task files built.** pytest **653 passed, 12 skipped** (unchanged across both sessions; no new tests, K7). Three task files across two sessions (**A**: `01`+`02` — the shared rules block, the renderer and its drift check, then the other three agents; **B**: `03` — the provenance join). **Exactly one migration in the whole spec** (`0048`, in `tasks/03`). ADRs [0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) (an agent's behavioural rules are authored once in the agent module and rendered into every execution path; a skill file may not author agent behaviour) + [0107](../../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) (a native run carries the dossier and packet it was admitted against; the in-chat confirmation stays a confirmation); VD1–VD10. Closes the "two execution models under one agent name" problem named by [ADR 0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) §3 and deferred by [ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §8 — **both models stay; the rules are authored once and rendered**, with the drift already verified real (four pairs, 2026-09-07). Session B also closed a gap the task file assumed did not exist: `feature-planning` had no `report-run` call at all before this session (disclosed, [phase-d impl-log](../../../../status/phase-d-implementation-log.md) 2026-09-07 session-B entry) — it now has one, so the provenance join is reachable for that skill too. Not exercised against the live hosted app — every criterion ran against a local `TestClient`/`uvicorn` instance and a scratch database ([phase-d impl-log](../../../../status/phase-d-implementation-log.md) 2026-09-07 session-B entry).

---

## Start here

This spec ensures that an agent’s behavioural rules are authored once in the agent module and rendered into every execution path, eliminating duplicated rule copies. The generated rules block is byte‑identical across the native plugin skills and the subprocess path, with a drift check guaranteeing consistency. Additionally, a native run now records the dossier and packet it was admitted against, enabling provenance linking between the run and its work request. The change closes the defect where loop agents had divergent rule copies and missing provenance, providing a single source of truth and traceability.

  | Pair | Rules present on the subprocess path and absent from the native one |
  |---|---|
  | `change_impact` | stack-agnostic; repo-profile-wins |
  | `code_correction` | stack-agnostic; repo-profile-wins |
  | `feature_build` | *"the Task File is an approved, ratified plan — implement it as written; do not re-plan, re-scope, or substitute"*; stack-agnostic; the widened refuse-if-unimplementable escape hatch |
  | `feature_planning` | **all of them — there is no quote at all.** Including *"scope is settled before you are called… ask about **how**, never **whether**"*. Step 2 currently invites the *whether* question that rule forbids |

  | Session | Task files | Why grouped |
  |---|---|---|
  | **A** | `01` + `02` | `01` builds the renderer and proves it end-to-end on one agent; `02` is its mechanical application to the other three. Splitting them strands a renderer with one consumer. **No migration.** `02` may not start until every criterion of `01` is verified. |
  | **B** | `03` | The one migration, a public CLI surface change, a hosted contract change and a plugin bump. Its own session by the one-migration rule. |

| # | Task file | Session | Delivers |
|---|---|---|---|
| 01 | [the shared rules block and the renderer](tasks/01-the-shared-rules-block-and-the-renderer.md) | A | `SHARED_RULES` factored out of one agent; `scripts/render_agent_rules.py --write｜--check`; the generated block in one `SKILL.md`; the Stop hook wired |
| 02 | [the other three agents, and feature-planning gains rules it never had](tasks/02-the-other-three-agents.md) | A | The remaining three pairs rendered; the completeness assertion; plugin bump + packaging entry |
| 03 | [a native run carries its admission provenance](tasks/03-the-native-run-carries-its-provenance.md) | B | Migration `0048`; `report-run --dossier-id/--packet-id`; ingest + read models; the four skills' Step 5 |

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

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| VD5 | **Exactly the four loop agents that reason natively:** `change_impact`, `code_correction`, `feature_planning`, `feature_build`. Closed from repository evidence, not asked: the other five skills (`product-understanding`, `incident-learning`, `infrastructure`, `devops`, `sre`) carry **zero** quoted rule lines and shell to subprocess commands, so they have no second copy to converge. **`feature-planning` is in scope despite having no quote** — absence is the more severe case, not an exemption. | ADR 0106 (verbatim-render pipeline); the §Review Notes footer |

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
