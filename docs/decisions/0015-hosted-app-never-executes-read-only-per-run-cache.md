# 0015. The hosted app never executes; a read-only, per-run cache stands in for a clone

**Status:** Accepted (decision recorded; nothing built) — further named exception: [ADR 0232](0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md) (repo docs and their link index, beside ADR 0075 and ADR 0193)
**Amended by:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (2026-09-17) — the per-run cache on our infrastructure is the default, consented to at repo connection; the never-durable-copy rule stands.
**Date:** 2026-08-23

## Context

[ADR 0014](0014-product-surfaces-as-one-platform-three-surfaces.md) commits to a hosted, multi-tenant
web app but explicitly leaves open "the hosting model" — whether the server ever runs agents against
customer code, and whether it ever holds a copy of that code. This is root question R1 in
[phase-d/decisions-required.md](../constitution/specs/phase-d/decisions-required.md), asked from three
specs ([01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D2,
[06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md) D1–D2,
[07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D2–D3) and once at the
vision layer ([vision/open-questions.md](../vision/open-questions.md) #17), because it decides the
security surface, whether `repo_connections` stores a credential, the per-org cost model, and whether
the trust-model split in [objective.md](../vision/objective.md) § Deployment models still holds.

[vision/open-questions.md](../vision/open-questions.md) #4 already resolved that the hosted path
absorbs trust/security packaging while the local/plugin path stays lower-trust-bar. This ADR decides
what "absorbing trust packaging" actually means for code custody, not just for release signing.

> **Narrowed 2026-09-01 by [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)**
> (unit D7): the "never holds a long-lived at-rest copy of customer source" / "keeps customer code
> off our infrastructure entirely" language below (originally lines 26, 35) no longer describes
> **documentation files** — the hosted app now holds a durable, verbatim, content-hash-versioned
> mirror of a connected repo's documentation, in its own table (`doc_mirror_files`), deleted on
> disconnect. The execution posture this ADR decides (no durable clone, no server-side execution
> against one) is otherwise **fully unchanged** — the exception is scoped to documentation text only,
> never source code.

## Decision

**The hosted app is a UI and orchestration layer. It never executes agent runs on its own compute
against a durable clone of customer code, and it never holds a long-lived at-rest copy of customer
source.**

Where an agent run needs repository contents, the platform uses a **read-only cache, populated for
the duration of a run (or a short concurrent-agent window on the same run) and evicted after** — not
a persistent clone. Two deployment shapes for that cache are both supported:

1. **Customer-hosted cache, our orchestration.** The cache pod runs in the customer's own cloud
   account; our control plane drives indexing, run dispatch, and eviction remotely. This is the
   default posture and keeps customer code off our infrastructure entirely.
2. **Our-hosted cache, opt-in.** A customer may instead let the cache run on our infrastructure
   (our pods) for simplicity. This is an explicit customer choice, not the default.

Both shapes are **scoped to Azure, AWS, and GCP only** — deliberately the same three clouds the
[Phase 1/07 webhook adapters](../constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md)
already integrate with over one `GitHubWebhookHandler`, rather than opening new cloud surface area.

Cache management must account for **multiple agents operating concurrently against the same repo
state** — the design point is efficiency (don't re-fetch per agent) without extending the code's
lifetime past the run.

### Rejected alternatives

- **Full server-side clone-and-execute (like most hosted SaaS code tools).** Simpler onboarding and
  a straightforward fleet view, but it is a full security review, credential storage, and per-org
  compute cost — and directly contradicts open-questions.md #4's "local path stays lower-trust-bar"
  resolution by making the hosted path the *higher*-custody one without an explicit decision to do so.
- **Hosted UI with zero server-side code contact at all (client-side index and upload only).**
  Closest to the local-first trust story, but makes multi-agent concurrent access to the same repo
  expensive (re-fetch/re-index per agent, per run) with no efficiency mechanism — the problem this
  ADR's cache model exists to solve.
- **Hosted-pods-only cache (no customer-VPC option).** Simpler to build and reason about for
  concurrency/eviction, but is unambiguously "we hold customer code" for the security review — the
  same trust bar as a full clone, just read-only. Rejected in favor of customer-VPC-by-default because
  it's the position closer to the existing local-first trust story.

## Consequences

- `repo_connections` ([01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md))
  does not need to store a long-lived clone credential for the customer-VPC shape; it needs
  credentials scoped to standing up and tearing down a cache pod in the customer's cloud account, or
  (opt-in shape) a repo-read credential scoped to our own pods.
- [06 Onboarding](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md) D1 is
  answered: code is never durably cloned server-side during onboarding; the codebase map is generated
  against the ephemeral per-run cache, not a persistent per-org index. D2 (how the map is generated
  server-side) is *informed* by this — no persistent per-org `codebase-memory-mcp` instance — but the
  exact mechanism is still an implementation choice for that spec.
- [05 Command Center](../constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md) D1
  (job queue wiring, resolved separately by
  [ADR 0016](0016-local-first-path-stays-independent-of-hosted-accounts.md)'s sibling decision R9) means
  enqueued runs execute against this cache model, not a credentialed hosted clone.
- [07 VS Code Parity](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D2 is
  answered: a signed-in extension always runs through local `agent-cli`; the hosted API is for shared
  state (approvals, run history, fleet view), never server-side execution.
- The trust-model taxonomy in [objective.md](../vision/objective.md) § Deployment models holds, refined:
  the hosted path is "hosted UI + orchestration," not "hosted execution." A security review of the
  hosted product now scopes to the cache pod's lifecycle and the control plane's access to it, not to
  a durable code store.
- Does not decide the specific cache technology, the control-plane-to-customer-VPC connectivity
  mechanism, or per-cloud implementation detail — those are [06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)'s
  and [01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)'s
  Implementation Plan concerns once scheduled.
- [vision/open-questions.md](../vision/open-questions.md) #17 is resolved by this ADR.
