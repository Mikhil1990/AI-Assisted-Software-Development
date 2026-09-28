# 0103. The admission boundary reaches every gate: the required set is fetched once per dossier, and a machine-triggered ingress *produces* a packet rather than consuming one

**Status:** Accepted — Amended by [0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md) — §3 (the ticket ingress produces a `feature_intent`) is retired with the ticket chain; every `plan` run is admission-checked.
**Date:** 2026-09-06
**Builds on / completes:** [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
— that ADR decided the check and unit D11 wired **two** of the six consumers in
[ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3. This one closes the rest. **It does not weaken §2's fail-closed rule; it says precisely where
that rule applies and why the one place it does not is not an exception to it (§3).**
**Builds on:** [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 (the six types), §4 (yellow is derived and gates nothing), §5 (a customer document is
shape-reviewed, never shape-signed); [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§5 (a persona outside the ratified set owes no packet); [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify); [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(cloud operations is read-and-propose); [ADR 0061](0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
§1 (SRE is a problem-finder); [ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
(a handler enqueues; the worker does the work); [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the hosted app never executes).
**Leaves untouched:** [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s
fail-open run-reporting spool.
**Scopes:** unit **D13**; spec [phase-d/22](../constitution/specs/phase-d/22-the-admission-boundary-reaches-every-gate/spec-plan.md).

## Context

[ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§2 states the goal plainly — a consuming agent that cannot verify its input packet does nothing — and
its Consequences say *"every consuming agent named in ADR 0099 §3's table gets the same check."* Unit
D11 delivered that for **two** consumers: `agent-cli build` (`feature_spec`, inline) and the plugin's
`feature-planning` / `feature-build` skills (via `agent-cli admit-packet`, which reaches the same
`agent_core/packet_admission.py::require_admitted_packet`). The remaining four were deferred on
2026-09-06 as a deliberate, user-confirmed partial, because none had a clean runtime entry point.

That deferral was correct and it is now the whole of the gap. Four facts, verified in the source on
2026-09-06, are what this decision has to resolve:

- **`agent-cli plan` is reached by two callers with opposite properties.** A human at a terminal, who
  can read a refusal and act on it; and `cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py`,
  which enqueues `plan --from-ticket` with no packet and no human anywhere in the path
  (`enqueue_webhook_job("plan", …)`). One required `--packet-id` cannot serve both.
- **There is no merge gate.** `FeatureBuildAgent` opens a **draft** PR and stops
  (`agent_core/agents/feature_build.py:160`), and `cmd_build` creates a `feature_build_pr` approval on
  the resulting URL (`agent_core/cli/plan_build.py:367`). "Feature Build's merge gate", the declared
  consumer of `test_plan`, is a role no code plays yet.
- **"Level-2 session" is a concept, not an entry point.** `_approve_level_1_decision`
  (`agent_monitoring/api/_helpers.py:2461`) cuts one signed `repo_handoff` packet per repo connection
  and nothing consumes them. There is no command whose job is to be a level-2 session.
- **The ratified set exists but nothing reads it.** `dossier_required_personas` shipped with D10, yet
  `GET /api/dossiers/{id}/required-packets` still returns all six types and says so in its own payload:
  `"required_set_source": "full-six (pre-D10 tasks/06 — the computed persona set does not exist yet)"`.
  The set does exist. The route was never narrowed, so the one read that could tell a consumer what a
  feature requires is telling it the wrong answer.

Two further facts shape the design rather than motivate it. **The packet the boundary actually enforces
today is invisible to the document layer**: `cmd_plan` writes its `feature_spec` with
`subject_type='run'` (`agent_core/cli/plan_build.py:228`) while the registry declares that type
`dossier`-subjected, and both `yellow.compute_yellow` and the required-packets route walk dossier
subjects only. And **the native-skill path and the `agent-cli` subprocess path do not share an agent at
all** — D11 established that the skills invoke no `agent_core` agent; deterministic CLI helpers gather
data and the coding-tool conversation reasons.

## Decision

### 1. A consumer that belongs to a dossier admits its **whole required set in one call**

`agent-cli admit-packet` gains a `--dossier-id` mode. Given a dossier, it fetches that dossier's
**ratified** required set, resolves the current packet for each type in it, and admits every one —
refusing on the first that fails, with [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§4's four-part diagnostic naming that type. The single-type door (`--packet-id --expected-type`) stays
exactly as it is, for headless and CI callers that know what they hold.

This is what makes the remaining consumers one mechanism instead of five wirings. No skill and no
command has to know the persona vocabulary, and a ratified set that changes needs no edit anywhere
downstream. It is also what
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §5 requires
in both directions: a persona outside the set is asked for nothing, and a persona inside it — including
`ux_designer`, which no consumer can demand today — is asked.

`GET /api/dossiers/{id}/required-packets` is narrowed to the ratified set and becomes the one read
behind this. A dossier whose level-1 gate has not yet been approved has **no ratified set**, and that is
distinct from an empty one: no ratified set is a refusal (nothing has decided what this feature needs
yet), an empty ratified set admits nothing and passes — the dependency-bump path ADR 0100 §3 exists to
keep short.

Placing the loop in `SKILL.md` prose instead was rejected: it puts the fail-closed logic in the one
place [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§3 says the check must not live, and a skill that skips an iteration under-enforces silently.

### 2. `--dossier-id` is how a run joins the document layer, and it is optional

`agent-cli plan` and `agent-cli build` take an optional `--dossier-id`. With it, the packets they write
are `subject_type='dossier'`, the ratified set applies, and yellow and the Required Inputs panel see
them. Without it they stay `subject_type='run'` and the check is the unconditional single-type one shipped
by D11.

Optional, not required, because
[ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§1 chose explicitness precisely so that *"it works headless and in CI where there may be no dossier"*.
Forcing every gated run into a dossier would spend that. Correcting the registry to call `feature_spec`
run-subjected was rejected the other way: it would permanently sever the plan→build packet from the
dossier that a real customer feature has, which is the case the document layer exists for.

### 3. A machine-triggered ingress **produces** a packet; it does not consume one

`agent-cli plan --from-ticket`, reached only from the ADO webhook worker, mints a
`draft` `feature_intent` packet from the ticket it fetched and proceeds. Nobody signs it automatically.
The feature reads **yellow** until a Business Stakeholder does.

**This is not an exemption from §2 of [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md),
and the distinction is the load-bearing part of this decision.** Fail-closed governs *consumption* — an
agent deciding whether to act on an input it was handed. An ingress is a *producer*: its job is to
create work, exactly as [ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
already frames the webhook path. Two properties make that safe, and both must hold or this collapses
into the bypass it must not be:

- **Nothing irreversible happens.** The ingress produces a spec, and that spec cannot become code
  without passing the `feature_spec_build` gate — a human signing act, already built and already
  fail-closed at `cmd_build`. The boundary is not removed; it is enforced one step downstream, at the
  first door a human is standing at.
- **The exemption cannot be invoked, only earned.** It is keyed to `--from-ticket`, which requires a
  ticket key, a provider, and a **successful** external fetch. There is no flag a caller can pass to
  reach it. A human-invoked `agent-cli plan --request …` requires `--packet-id` and fails closed
  exactly as `build` does.

**The provenance is `customer_upload`, not `agent`.** The document is the customer's, authored in their
tracker outside our loop; `produced_by` is `"<provider>:<work-item-key>"`. Recording it as `agent`
would be a provenance lie in the one system whose stated purpose is first-class provenance
([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)).
`Ticket.is_thin` — already computed, already carried through `cmd_plan` — is written as the packet's
shape-review verdict, tagged with its deterministic source so it is never mistaken for
[ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§5's bounded LLM pass. A thin ticket therefore fires the existing `shape_review_thin_or_missing`
yellow condition with no new yellow logic at all.

Auto-**signing** on the ticket author's behalf was rejected: it makes a machine decide that a human
ratified something, which is [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
and the substitution ADR 0099 §5 already refused. Refusing the job outright was rejected too: the
refusal would print to a worker's stderr where nobody is watching, and a fail-closed boundary is only
tolerable when the refusal always reaches someone who can act on it (ADR 0101 §4).

### 4. The merge gate is the `feature_build_pr` approval, and `test_plan` is admitted before it opens

No new approval type and no new stop. When `qa_test_owner` is in the ratified set, Feature Build's
self-check **drafts** a `test_plan` packet from the tests it actually wrote (`producer='agent'`), and
the runtime admits a signed `test_plan` **before creating the `feature_build_pr` approval**. Unadmitted
⇒ non-zero, no gate opened, no draft PR left dangling in someone's queue with nothing to judge it by.

The check sits at PR-gate-open rather than at the start of the run, and that placement is deliberate:
the build is what *produces* the plan, so admitting at Step 0 would be circular. An agent may draft;
only a human signature admits — the same split `cmd_plan` already runs for `feature_spec`, where the
agent writes the `draft` and the PM's approval of the gate is the signing act.

A hosted-side guard on approval *resolution* was rejected: it splits one rule across two enforcement
sites with different failure modes, against ADR 0101 §3's one implementation.

### 5. The level-2 session is a command

`agent-cli level-2 --handoff-packet-id <id> --repo-path <…>`. It admits `repo_handoff` **keyed on that
repo's `repo_connection_id`** — so a multi-repo feature admits the right packet per repo, which the
envelope's `repo_connection_ids` and `require_admitted_packet`'s existing parameter already support —
then plans against the hand-off's `slice` and `seam_contracts`. **It produces that repo's own
`feature_spec` packet**, scoped to the same connection, so the per-repo build is admitted by the
identical path a single-repo build is.

`_approve_level_1_decision` enqueues one level-2 job per repo with the packet id it just created. It is
already looping the dispatch's repos to cut those packets, so the id never travels by convention.

Overloading `agent-cli plan` to accept either a `feature_intent` or a `repo_handoff` was rejected as the
two-lookup-paths shape ADR 0101 §1 refused. Leaving level-2 to a plugin skill was rejected under
[ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) — it would make a
lifecycle step reachable through one vendor's plugin only, and nothing would enqueue it.

### 6. `deployment_view` is admitted at proposal **creation**, in the runtime

An agent must hold a signed `deployment_view` before it may post a change proposal that opens a
`cloud_change` approval. The check goes in the execution runtime before `post_cloud_proposal`, not in
the hosted resolution handler — the hosted app never executes
([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)) and one rule gets one
enforcement site.

The three cloud agents are **not** symmetric, and this is where "every agent is checked" would go wrong
if applied mechanically:

- **Infrastructure produces** the `deployment_view` from its read-only cloud read (`resources`, `drift`),
  and gets no admission step while it proposes nothing.
- **DevOps consumes** it — it is the agent that posts proposals — and gets the Step 0 check.
- **SRE gets neither.** [ADR 0061](0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
  §1 makes it a problem-finder that opens no approval and proposes nothing. An agent that never asks
  anyone to act on its output has no gate to guard.

Nothing here permits a cloud mutation. [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
stands unchanged: the packet gates whether a *proposal* may be opened, never whether a change may be
applied.

### 7. The six types are the whole of the packet model, and three agent outputs stay outside it

The completeness sweep this unit exists to close is recorded in
[phase-d/22](../constitution/specs/phase-d/22-the-admission-boundary-reaches-every-gate/spec-plan.md)
§ *The completeness table*. Its conclusion is that after this unit **every consumer named in ADR 0099 §3
is wired and every producer writes its packet**, and that three agent outputs are legitimately outside
the packet model rather than missing from it:

- **Product Understanding's** output is consumed in-process within one run and by the level-1 dispatch.
  ADR 0099's Consequences already say `ContextBus` "remains an in-process carrier within one run"; this
  is that case, not a gap.
- **Change Impact's** report is consumed by a PR comment and a `pr_review` approval
  ([ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)),
  not by another agent. It is an approval payload, which
  [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §2 keeps deliberately separate from a packet.
- **Incident Learning → Code Correction is the one genuine untyped agent-to-agent hand-off left.** It
  stays untyped here, because ADR 0099 §3 froze the type list and a seventh type is a decision change,
  and because the live trigger that would exercise it (phase-3/03, unit A2) is not built. **This is the
  one place a seventh packet type will be legitimately argued**, and it is recorded so that the argument
  starts from a named gap rather than a rediscovery.

### 8. Converging the two execution models is **not** this unit

D11 established that the native skills invoke no `agent_core` agent — deterministic CLI helpers gather
data and the coding-tool conversation reasons — so "two execution models under one agent name" is an
execution-architecture problem, not an admission problem.
[ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§3's actual requirement is *one implementation both paths reach*, and `agent-cli admit-packet` satisfies
it; every consumer added here reaches the same function through the same door. Folding the convergence
in would turn an admission-boundary spec into a runtime rewrite. **It is named as its own unit and
deferred — not resolved, and not deepened.**

## Rejected alternatives

- **Hard-code one packet type per consumer and ignore the ratified set.** Rejected: it contradicts
  ADR 0100 §5 in both directions — it demands packets from personas the architect did not ratify, and it
  can never demand `ux_intent` when they did.
- **A separate `agent-cli required-packets` read, with the skill looping `admit-packet` per type.**
  Rejected: composable, but it relocates the fail-closed loop into `SKILL.md` prose, and a forgotten
  iteration under-enforces with no signal.
- **Auto-sign the ticket-originated `feature_intent`, attributed to the work-item author.** Rejected —
  ADR 0035, and the same substitution ADR 0099 §5 refused for the shape reviewer.
- **Refuse the webhook job when it has no packet.** Rejected: it addresses the refusal to nobody and
  converts the ADO integration into a queue of failed jobs.
- **A new `agent-cli merge-gate` command and a new approval type.** Rejected: a new type across two DB
  backends and the SPA, to buy a name for a role the `feature_build_pr` approval already plays — and it
  reads as a third unconditional stop against [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7.
- **Enforce `test_plan` or `deployment_view` at approval resolution, hosted-side.** Rejected: two
  enforcement sites for one rule; the second can only ever fire when the first was bypassed.
- **Belt-and-braces — check in the runtime *and* at resolution.** Rejected for the same reason, and it
  is the version that looks most responsible while being hardest to keep in agreement.
- **Give all three cloud agents a Step 0 check.** Rejected: SRE proposes nothing and opens no approval,
  so a check on it guards no gate; "every agent is checked" applied without reading ADR 0061 produces
  exactly this error.
- **Make `--dossier-id` required.** Rejected: it spends ADR 0101 §1's headless/CI property to buy
  uniformity.

## Consequences

- **`agent-cli plan` gains a required `--packet-id` on its human-invoked path** — the second breaking
  CLI change of this boundary, after `build`. `map/05-surface-map.md` and
  `docs/status/plugin-packaging.md` must both record it, and the plugin version bumps.
- **`GET /api/dossiers/{id}/required-packets` changes what it returns** — the ratified set, not all six.
  Anything reading it inherits a narrower list, and a dossier before level-1 approval now returns "no
  ratified set" rather than six types.
- **Two new commands** — `agent-cli level-2` and `admit-packet`'s `--dossier-id` mode — and one new
  enqueue fan-out from `_approve_level_1_decision`. `map/03-runtime-flows.md` and `map/05` both change.
- **Three more `SKILL.md` files gain a Step 0** (`devops`, and the level-2 route through
  `feature-planning`), and `feature-build`'s recorded `ux_intent`/`test_plan` gap closes.
- **No migration.** Everything this needs was created by D10's `packets` table.
- **The ADO path starts producing packets**, so an org using the ticket integration will see
  `feature_intent` rows and yellow features where it previously saw neither. That is the intended
  visibility, and it is a behaviour change worth naming to a customer before it appears.
- **A seventh packet type has one named candidate and one only** — Incident Learning → Code Correction,
  gated on unit A2 existing. Anything else proposing a new type is changing ADR 0099 §3.

## Amendment (2026-09-28) — ADR 0226 retires the ADO ticket chain

[0226](0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md): work enters only through the web app and Claude Code. The ADO ticket chain (`/ado-webhook`,
`AdoBoardsWebhookHandler`, `plan --from-ticket`, the ticket `feature_intent` mint, the spec
write-back, the ADO Boards client, the lookup by ADO project) is removed. The parts of this ADR that
describe it are historical; everything else here stands.
