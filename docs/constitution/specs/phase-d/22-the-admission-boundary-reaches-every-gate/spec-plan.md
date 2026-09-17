# Spec Plan: The admission boundary reaches every gate

**Unit:** D13 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-06 · unit D13 · **B1 (`tasks/01`+`02`) built & verified 2026-09-06; B2 (`tasks/03`+`04`) built & verified 2026-09-06; B3 (`tasks/05`+`06`) built & verified 2026-09-06** ([phase-d impl-log](../../../../status/phase-d-implementation-log.md)) — **unit D13 complete, all six task files built.** stream `agent-context` · six task files across three sessions (B1: `01`+`02`, B2: `03`+`04`, B3: `05`+`06`), **no migration in the whole spec**. [ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md); VD1–VD12 below. Closes D11's deliberate partial: the four consumers in [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 that D11 left unwired — headless `agent-cli plan` (`feature_intent`, closed B1), the QA merge gate (`test_plan`, closed B2), the level-2 session (`repo_handoff`, closed B2), the `cloud_change` gate (`deployment_view`, B3) — plus ratified-set-conditional admission (closed B1) and the per-agent completeness sweep (B3). Mode A closed with no code ([status/agent-context.md](../../../../status/agent-context.md), 2026-09-06).

---

## Start here

This spec wires the remaining four consumers to the admission boundary so that every consumer listed in ADR 0099 §3 refuses to run without an admitted packet. It adds an optional `--dossier-id` mode that fetches the ratified required set in one call, while preserving the original single‑packet check for headless callers. The change closes two live bugs, narrows the required‑packets API to the ratified set, and introduces the `level‑2` session command and cloud‑view admission without any migration.

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | none | `01` builds the ratified-set read that every later task calls; `02` is its first and hardest consumer (a breaking CLI change plus the ingress path). Splitting them ships a spine with nothing hanging off it and no evidence it fits |
  | **B2** | `03` + `04` | none | Both are consumers of `01`'s spine on the feature path, and `04` produces the per-repo `feature_spec` that `03`'s build then admits — the multi-repo loop only closes if they land together |
  | **B3** | `05` + `06` | none | The cloud path is a different agent family with its own ADR (0057/0061) and no dossier; `06` is the invariant that proves the whole set is wired, and it can only be written once `05` is |
| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-ratified-set-spine.md) — the ratified required set becomes readable: the route narrows, the runtime can fetch it, and `admit-packet --dossier-id` admits the whole set in one call | none |
| [`02`](tasks/02-plan-gains-the-boundary-and-the-ticket-ingress-produces-a-packet.md) — `agent-cli plan` requires `--packet-id` on the human path and gains `--dossier-id`; the ADO ingress mints a `customer_upload` `feature_intent` and proceeds yellow | none |
| [`03`](tasks/03-the-build-path-and-the-qa-merge-gate.md) — `cmd_build --dossier-id`, conditional `ux_intent`, and the QA merge gate: `test_plan` drafted by the self-check and admitted before `feature_build_pr` opens | none |
| [`04`](tasks/04-the-level-2-session-is-a-command.md) — `agent-cli level-2` admits `repo_handoff` per `repo_connection_id`, is enqueued per repo by level-1 approval, and produces that repo's `feature_spec` | none |
| [`05`](tasks/05-the-cloud-change-gate-and-the-deployment-view.md) — Infrastructure produces `deployment_view`; DevOps admits it before posting a proposal; SRE gets neither | none |
| [`06`](tasks/06-the-completeness-invariant.md) — the completeness table lands in the map, and one invariant makes an unwired consumer or an unwritten producer a failing check rather than a discovery | none |

---

## Review Notes

**Read these now, not at review time. Each names a regression that passes a naive reading of the
success criteria.**

1. **ADR 0103 §3 is the note to get right, and the easiest to implement wrongly in either direction.**
   The ingress produces a `draft` packet and proceeds; it does **not** call the admission check and then
   swallow the refusal. An implementation that admits-then-catches has built a bypass with a `try`
   around it, and it will pass any test that only asserts "the ticket job succeeds". Assert instead that
   the ingress path **creates a packet row** and that `require_admitted_packet` is **not called** on it.
2. **The exemption must be unreachable by flag.** After `tasks/02`, `grep` the whole tree for any new
   skip / force / offline / no-check spelling and find none — the same grep D11 ran against
   `claude_plugin/` (`tasks/03` criterion 3), widened to the repo. A human-invoked
   `agent-cli plan --request …` with no `--packet-id` must exit non-zero.
3. **"No ratified set" and "empty ratified set" are different answers** (VD3). Collapsing them is the
   cheap branch and it fails in the dangerous direction: a dossier whose level-1 gate has not been
   approved would admit nothing and proceed, which is a feature built before anyone decided who needed
   to sign for it. Assert both cases separately, with opposite outcomes.
4. **The QA check goes at PR-gate-open, not at Step 0** (VD9). At Step 0 it is circular — the build has
   not written the tests yet — and an implementation that puts it there will appear to work on a dossier
   where a human already signed a `test_plan`, and deadlock on every other one.
5. **`test_plan` and `ux_intent` are conditional; `feature_spec` is not.** A build must still refuse
   without `feature_spec` when there is no dossier at all (D11's behaviour, unchanged by VD4). An
   implementation that routes everything through the ratified set will silently stop enforcing
   `feature_spec` on the `--dossier-id`-less path, which un-fixes the original bug ADR 0101 was written
   for. Assert the no-dossier build still refuses.
6. **Still exactly one validation function.** `grep -rn "def require_admitted_packet" agent_core/` must
   return **1** after every task. The `--dossier-id` mode is a loop *around* it, never a second copy,
   and no consumer added here may re-implement any part of the validation.
7. **Never refuse on yellow** (ADR 0039, ADR 0099 §4). A ticket-originated feature is yellow by design
   from the moment `tasks/02` lands — that is the *expected* state, not a failure. Nothing added by this
   spec may call `compute_yellow`, and a test must show a yellow feature building normally.
8. **`agent-cli plan --packet-id` is a breaking change to a public CLI surface**, the second on this
   boundary. It goes in `map/05-surface-map.md` and `docs/status/plugin-packaging.md` with the plugin
   version bump, not slipped in.
9. **SRE gets no check** (VD11). "Every agent is checked" applied mechanically produces a Step 0 on
   `sre`, which guards no gate and contradicts ADR 0061 §1. If a task file grows one, the decision is
   changing.
10. **Nothing in `tasks/05` may issue a cloud mutation**, and the existing read-only grep test over
    `agent_core/integrations/` and the cloud-ops modules must still pass unchanged.
11. **The required-packets route is a read, not a gate.** Narrowing it to the ratified set is correct;
    adding a refusal to it would be enforcement in the hosted app, which ADR 0101 rejected and ADR 0015
    forbids.
12. **`repo_handoff` stays write-once** (D8 / ADR 0094 §3). `tasks/04` consumes it and must not touch
    `create_packet`'s refusal-to-overwrite branch. A level-2 session that re-runs admits the *same*
    packet; it never cuts a new one.

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
