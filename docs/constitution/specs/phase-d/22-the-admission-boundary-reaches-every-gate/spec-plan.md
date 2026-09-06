# Spec Plan: The admission boundary reaches every gate

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D13 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** [phase-d/19](../19-typed-handoff-packets/spec-plan.md) / D10 (**all seven task files**) and [phase-d/20](../20-mandatory-packet-inputs/spec-plan.md) / D11 (**all three**) — both `built` 2026-09-06. This spec adds consumers to a check that already exists; it does not re-invent one. Independent of [phase-d/21](../21-decision-verbs-and-feature-scoring/spec-plan.md) / D12.
**Governing ADR:** [0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md), which completes [ADR 0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md). **Read both in full before writing anything.**
**Status:** `built` · 2026-09-06 · unit D13 · **B1 (`tasks/01`+`02`) built & verified 2026-09-06; B2 (`tasks/03`+`04`) built & verified 2026-09-06; B3 (`tasks/05`+`06`) built & verified 2026-09-06** ([phase-d impl-log](../../../../status/phase-d-implementation-log.md)) — **unit D13 complete, all six task files built.** stream `agent-context` · six task files across three sessions (B1: `01`+`02`, B2: `03`+`04`, B3: `05`+`06`), **no migration in the whole spec**. [ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md); VD1–VD12 below. Closes D11's deliberate partial: the four consumers in [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 that D11 left unwired — headless `agent-cli plan` (`feature_intent`, closed B1), the QA merge gate (`test_plan`, closed B2), the level-2 session (`repo_handoff`, closed B2), the `cloud_change` gate (`deployment_view`, B3) — plus ratified-set-conditional admission (closed B1) and the per-agent completeness sweep (B3). Mode A closed with no code ([status/agent-context.md](../../../../status/agent-context.md), 2026-09-06).

---

## Start here

- **What this delivers, in one sentence:** every consumer named in
  [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3 refuses to run without its admitted input packet, every producer in that table writes one, and the
  set a given feature requires is the **ratified** set rather than a hard-coded list — so "nothing
  skipped" becomes a property a `grep` can prove rather than a claim.
- **What D11 left, named exactly.** `agent_core/packet_admission.py::require_admitted_packet` exists,
  fails closed, and is reached from two doors. Its callers are `cmd_build` (`feature_spec`, inline,
  `agent_core/cli/plan_build.py:283`) and `agent-cli admit-packet`
  (`agent_core/cli/native.py::cmd_admit_packet`), which the `feature-planning` / `feature-build`
  `SKILL.md` files call at Step 0. **Four consumers have no call site**, and the ratified set
  ([ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md))
  is read by nothing.
- **The two live bugs this also closes**, both verified 2026-09-06:
  1. `GET /api/dossiers/{id}/required-packets` returns all six types and labels its own answer
     `"full-six (pre-D10 tasks/06 — the computed persona set does not exist yet)"`
     (`agent_monitoring/api/_app.py:4257`). `dossier_required_personas` shipped; the route was never
     narrowed.
  2. `cmd_plan` writes its `feature_spec` packet with `subject_type='run'`
     (`agent_core/cli/plan_build.py:228`) while `agent_monitoring/packet_types.py` declares that type
     `dossier`-subjected — so the one packet the boundary enforces today is invisible to
     `yellow.compute_yellow` and to the Required Inputs panel, both of which walk dossier subjects only.
- **Read before writing anything:**
  [ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
  in full — **§3 especially**, which is the one place this spec looks like it is loosening ADR 0101 and
  is not; this spec's **Review Notes** and **completeness table**; the task file for the step you are
  on; the two [phase-d/20](../20-mandatory-packet-inputs/spec-plan.md) entries in
  [status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) dated
  2026-09-06; and the last two entries of [status/agent-context.md](../../../../status/agent-context.md).
- **Six task files, grouped into three sessions** ([CLAUDE.md §2](../../../../../CLAUDE.md) permits a
  spec to group its task files, and this spec does):

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | none | `01` builds the ratified-set read that every later task calls; `02` is its first and hardest consumer (a breaking CLI change plus the ingress path). Splitting them ships a spine with nothing hanging off it and no evidence it fits |
  | **B2** | `03` + `04` | none | Both are consumers of `01`'s spine on the feature path, and `04` produces the per-repo `feature_spec` that `03`'s build then admits — the multi-repo loop only closes if they land together |
  | **B3** | `05` + `06` | none | The cloud path is a different agent family with its own ADR (0057/0061) and no dossier; `06` is the invariant that proves the whole set is wired, and it can only be written once `05` is |

  **The group is the session unit — do not take more than the group.** Each task file's Evaluation
  Criteria are verified **in full, with real signals, before the next task in the group starts** — not
  in one pass at the end. A B1 that reaches `02` with `01`'s criteria unchecked has already failed,
  whatever the suite says.
- **No migration in this spec, at all.** Everything this needs was created by D10's `packets` table. If
  a task reaches for `alembic revision`, stop and report it.
- **Test baseline:** record `uv run pytest` before your first edit. D11 closed at **653 passed, 12
  skipped** (2026-09-06). If yours differs, say so before starting rather than absorbing it.
- **Out of scope, named so a task does not drift into it:**
  - **Creating, signing, uploading or shape-reviewing packets** — all D10, all built. This spec adds
    consumers and two producers; it changes no signing path.
  - **A seventh packet type.** The six are frozen (ADR 0099 §3). The one named candidate — Incident
    Learning → Code Correction — is recorded in the completeness table as deferred, gated on unit A2.
  - **Converging the native-skill and `agent-cli` execution models** (ADR 0103 §8). Its own unit. Every
    consumer here reaches the existing shared function through the existing shared door.
  - **Any change to what makes a feature yellow**, or any code that branches on yellow to refuse work
    (ADR 0039, ADR 0099 §4).
  - **Enforcement in the hosted API.** The hosted app never executes
    ([ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)).
    Narrowing the required-packets *read* is not enforcement; a guard in an approval-resolution handler
    would be, and is rejected (ADR 0103 §4, §6).
  - **Any cloud mutation.** ADR 0057 stands: the packet gates whether a *proposal* may be opened, never
    whether a change may be applied.
  - **A scheduler or poller** ([ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)).

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-ratified-set-spine.md) — the ratified required set becomes readable: the route narrows, the runtime can fetch it, and `admit-packet --dossier-id` admits the whole set in one call | none |
| [`02`](tasks/02-plan-gains-the-boundary-and-the-ticket-ingress-produces-a-packet.md) — `agent-cli plan` requires `--packet-id` on the human path and gains `--dossier-id`; the ADO ingress mints a `customer_upload` `feature_intent` and proceeds yellow | none |
| [`03`](tasks/03-the-build-path-and-the-qa-merge-gate.md) — `cmd_build --dossier-id`, conditional `ux_intent`, and the QA merge gate: `test_plan` drafted by the self-check and admitted before `feature_build_pr` opens | none |
| [`04`](tasks/04-the-level-2-session-is-a-command.md) — `agent-cli level-2` admits `repo_handoff` per `repo_connection_id`, is enqueued per repo by level-1 approval, and produces that repo's `feature_spec` | none |
| [`05`](tasks/05-the-cloud-change-gate-and-the-deployment-view.md) — Infrastructure produces `deployment_view`; DevOps admits it before posting a proposal; SRE gets neither | none |
| [`06`](tasks/06-the-completeness-invariant.md) — the completeness table lands in the map, and one invariant makes an unwired consumer or an unwritten producer a failing check rather than a discovery | none |

---

## Verified Decisions

All closed 2026-09-06. **A task file states these; it never re-opens one as a fork.**

| # | Decision |
|---|---|
| **VD1** | A dossier-bound consumer admits its **whole ratified required set in one call** — `agent-cli admit-packet --dossier-id <id>` — refusing on the first type that fails, with ADR 0101 §4's four-part diagnostic naming that type. The single-type door (`--packet-id --expected-type`) is unchanged and stays, for headless and CI callers that know what they hold. |
| **VD2** | The loop over the required set lives **in the runtime, not in `SKILL.md` prose**. A skill runs exactly one Step 0 command however many personas were ratified, and knows no persona vocabulary. |
| **VD3** | `GET /api/dossiers/{id}/required-packets` returns the **ratified** set, not all six. **No ratified set** (level 1 not yet approved) and an **empty** ratified set are different answers: no set ⇒ the consumer refuses; empty set ⇒ nothing to admit, the consumer proceeds (ADR 0100 §3's dependency-bump path). |
| **VD4** | `agent-cli plan` and `agent-cli build` take an **optional `--dossier-id`**. Given ⇒ packets are `subject_type='dossier'`, the ratified set applies, yellow and the Required Inputs panel see them. Absent ⇒ `subject_type='run'` and the unconditional single-type check D11 shipped. **Not required** — ADR 0101 §1 chose explicitness so the boundary works with no dossier, and this spends none of that. |
| **VD5** | On its **human-invoked** path `agent-cli plan` requires `--packet-id` expecting `feature_intent` and fails closed. This is the second breaking CLI change of this boundary and is recorded as one. |
| **VD6** | **A machine-triggered ingress produces a packet; it does not consume one.** `plan --from-ticket` mints a `draft` `feature_intent` and proceeds. This is not an exemption from ADR 0101 §2: fail-closed governs *consumption*, nothing irreversible happens (the spec cannot become code without the already-fail-closed `feature_spec` gate), and the path cannot be *invoked* — only earned by a successful external ticket fetch. **There is no flag that reaches it.** |
| **VD7** | The ticket-originated packet is `producer='customer_upload'`, `produced_by='<provider>:<work-item-key>'` — the document is the customer's. **Never `producer='agent'`** (a provenance lie) and **never auto-signed** (ADR 0035; the substitution ADR 0099 §5 refused). `Ticket.is_thin` is written as the shape-review verdict, tagged with its deterministic source so it is never mistaken for ADR 0099 §5's bounded LLM pass. |
| **VD8** | **The merge gate is the existing `feature_build_pr` approval.** No new approval type, no new stop. When `qa_test_owner` is ratified, the runtime admits a signed `test_plan` **before creating that approval** — unadmitted ⇒ non-zero, no gate, no dangling draft PR. |
| **VD9** | Feature Build's self-check **may draft** the `test_plan` packet (`producer='agent'`) from the tests it wrote; **only a human signature admits it**, the same split `cmd_plan` already runs for `feature_spec`. The check sits at PR-gate-open, **not Step 0** — the build is what produces the plan, so Step 0 would be circular. |
| **VD10** | The level-2 session is a command: `agent-cli level-2 --handoff-packet-id <id> --repo-path <…>`. It admits `repo_handoff` **keyed on that repo's `repo_connection_id`**, and **produces that repo's own `feature_spec`** so the per-repo build is admitted by the identical path. `_approve_level_1_decision` enqueues one job per repo with the id it just created. |
| **VD11** | `deployment_view` is admitted at proposal **creation**, in the execution runtime, before `post_cloud_proposal` — one rule, one enforcement site. **Infrastructure produces** it and gets no check; **DevOps consumes** it and gets Step 0; **SRE gets neither** (ADR 0061 §1 — a problem-finder that opens no approval has no gate to guard). |
| **VD12** | Three agent outputs are **legitimately outside** the packet model, not missing from it: Product Understanding's (in-process within one run, ADR 0099 Consequences), Change Impact's report (an approval payload, ADR 0099 §2). Incident Learning → Code Correction is the **one** genuine untyped agent-to-agent hand-off, deferred with its condition named (unit A2 must exist first) — and it is the only place a seventh type may be argued. |

---

## The completeness table

**This is the check on "nothing skipped", and `tasks/06` turns it into an executable invariant.**
State after this spec is built. "Wired" means a call site exists that refuses.

| Agent / gate | Consumes | Produces | State after D13 |
|---|---|---|---|
| **Product Understanding** | — | the computed required-persona set (into the level-1 dispatch); `ContextBus` fields | **Outside the packet model by decision** (VD12) — consumed in-process within one run |
| **Feature Planning** | `feature_intent` | `feature_spec` | consume **wired `tasks/02`** (human path required; ingress produces instead, VD6) · produce **built** (D11 B1) |
| **Feature Build** | `feature_spec`; `ux_intent` when `ux_designer` is ratified | `test_plan` draft (self-check) | `feature_spec` **built** (D11 B1) · `ux_intent` **wired `tasks/03`** · `test_plan` produce **wired `tasks/03`** |
| **QA merge gate** (= the `feature_build_pr` approval, VD8) | `test_plan` when `qa_test_owner` is ratified | — | **wired `tasks/03`** |
| **Level-2 session** (`agent-cli level-2`, VD10) | `repo_handoff`, keyed on `repo_connection_id` | that repo's `feature_spec` | **wired `tasks/04`** (both halves) |
| **Level-1 dispatch** (`_approve_level_1_decision`) | — | `repo_handoff`, one per repo, signed, write-once | **built** (D8 / D10) |
| **Business Stakeholder** (human) | — | `feature_intent` | **built** (D10 sign/upload/absent routes) |
| **UX designer** (human) | — | `ux_intent` | **built** (D10; `UX_INTENT_GATE` exists) |
| **QA / Test Owner** (human) | — | `test_plan` (signs the agent draft, or produces their own) | **built** (D10) |
| **Infrastructure** | — | `deployment_view` from its read-only cloud read | produce **wired `tasks/05`**; no check by decision (VD11) |
| **DevOps** | `deployment_view` | a `ChangeProposal` → a `cloud_change` approval (**not** a packet — ADR 0099 §2) | consume **wired `tasks/05`** |
| **SRE** | — | a reliability-posture digest (**not** a packet) | **neither, by decision** (VD11 / ADR 0061 §1) |
| **Change Impact** | a diff | an impact report → PR comment + `pr_review` approval | **Outside the packet model by decision** (VD12) — an approval payload |
| **Incident Learning** | incident signal (unit A2, not built) | a correlation → Code Correction | **Deferred, named** (VD12) — the one genuine untyped hand-off; revisit when A2 exists |
| **Code Correction** | that correlation | a patch → PR | same row as above |

Agents outside the loop this table covers — `audit`, `infra_audit`, `onboarding`, `product_import`,
`pr_review`, `session_digest` — exchange nothing with another agent and are outside the packet model
without a decision being needed.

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
