# 0036. Azure, GCP and AWS are all first-class customer deployment targets

**Status:** Accepted (decision recorded; packaging is the unbuilt part)
**Date:** 2026-08-27

## Context

Three cloud adapters exist in code — `cloud_deployment/agent_serverless/adapters/{azure_functions,
gcp_functions,aws_lambda}.py` — all delegating to one cloud-agnostic `GitHubWebhookHandler`, with no
agent logic forked per cloud. All three are verified locally through their `*_local_runner.py` scripts.

All three also share one unbuilt step: none can actually be deployed without a manual vendoring/wheel
build, because this repo's package is unpublished and every cloud's build system resolves dependencies
from PyPI ([status/not-built.md](../status/not-built.md),
[cloud_deployment/README.md](../../cloud_deployment/README.md)).

The docs have drifted toward treating one cloud as the real target and the others as follow-on:
[objective.md](../vision/objective.md) calls Azure the reference and the roadmap once framed GCP as
first because of one external tester. Meanwhile the hosted platform itself runs on Azure, which is a
*separate* fact that has been blurring into the customer-side story.

## Decision

**A customer may connect on Azure, GCP or AWS. All three are first-class; none is a "later" cloud.**

- **Customer-side cloud choice is not ours to make.** An org standardised on AWS is not a worse fit than
  one on Azure. Being unable to serve them is a product failure — the same reasoning
  [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) applied to coding
  tools, applied to clouds: they are the customer's ground, not our differentiator.
- **The deploy packaging gap must be closed for all three, not one.** This is the concrete work this ADR
  names. Doing it for one cloud and deferring the others recreates the tiering this decision rejects.
- **One handler, thin adapters — unchanged and reaffirmed.** No agent logic may fork per cloud
  ([objective.md § Multi-cloud delivery](../vision/objective.md)). If a capability cannot be expressed
  through the shared handler, that is a design problem to solve, not a reason to special-case a cloud.
- **This is about where a *customer* runs. It is not about where we host.** The hosted platform runs on
  Azure ([07-deployment-view.md](../architecture/07-deployment-view.md)), and nothing here changes that
  or makes it multi-cloud. Keeping the two apart matters:
  [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) already allows the read-only
  per-run cache to run **in the customer's own cloud** with our control plane orchestrating it — that is
  exactly the seam this decision widens.

## Rejected alternatives

- **Pick one cloud, do it properly, add others on demand.** The conventional and cheaper answer, and
  rejected because "on demand" arrives as a lost deal, not as a scheduled task. The adapters already
  exist; the remaining work is packaging, which is largely the same shape three times.
- **Treat the cloud a customer runs on as their problem — ship a container and documentation.** Rejected:
  it pushes the integration cost onto the buyer at exactly the moment they are deciding whether this is
  worth adopting.

## Consequences

- **[status/not-built.md](../status/not-built.md)'s "GCP / AWS / Azure deploy packaging" row is now a
  gap against a decision**, not a neutral to-do. It is one of the concrete things a signed org would
  need on day one, per [ADR 0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)'s
  amendment.
- The trust-model taxonomy in [objective.md § Deployment models](../vision/objective.md) (A / B / A′) is
  unaffected — this decision is about which clouds Model B and A′ can land on, not about the models.
- Any phase re-cut must be able to schedule "close the packaging gap" **once, covering three clouds**,
  rather than three times in three places.
- No agent, spec, or screen may branch on cloud identity. If one needs to, raise it as a seam
  (guardrail K1) rather than editing through.
