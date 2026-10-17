# 0054. A connected organization is granted read access to the platform monorepo so the runtime resolves

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0228](0228-distribution-is-a-public-marketplace-repo-plus-a-release-attached-wheel.md) made the marketplace public and ships the CLI as a release wheel; no org needs monorepo read access to install. Read this ADR as history.
**Date:** 2026-08-30
**Amends:** [0052](0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §1 — the
clause "The marketplace repo is **separate from this monorepo** so granting an org access to the
distribution never grants access to platform source."
**Builds on:** [0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
(local execution is provisioned to an organization),
[0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
(open-sourcing waits for one external org).

## Context

ADR 0052 chose a private, org-scoped marketplace and a pinned-Git-ref install for
`agent-platform`, and asserted the marketplace repo would be "separate from this monorepo so
granting an org access to the distribution never grants access to platform source."

Implementing unit R2 (spec [phase-b/16](../constitution/specs/phase-b/16-publish-runtime-distribution/spec-plan.md))
showed that assertion cannot hold as written with the chosen mechanism:

- The plugin's six skills shell out to `agent-cli`, which **is** the `agent-platform` package,
  whose `pyproject.toml` sits at the root of **this monorepo**. `pip install "agent-platform @
  git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@<tag>"` therefore requires the
  installing developer to have git **read access to this monorepo**.
- The marketplace manifest's plugin `source` is a `git-subdir` reference into `claude_plugin/`
  of the same monorepo (VD6 keeps `claude_plugin/` here as the source of truth), so
  `claude plugin install` needs the same read access.

A truly isolated distribution repo would require either vendoring `agent_core` into it (rejected
by ADR 0052) or a build-and-mirror step pushing package + plugin content into a second repo on
every release (extra machinery, a second place to drift). Neither was in R2's scope.

The user was asked and chose to **accept monorepo read access for connected orgs** rather than
build the mirror. This ADR records that, since it contradicts ADR 0052 §1 as written (CLAUDE.md
§3.3 / guardrail K1 — a seam needs an ADR).

## Decision

**A connected organization is granted read access to the platform monorepo
(`Mikhil1990/AI-Assisted-Software-Development`) as part of its connection to the hosted platform.**
That single grant is what resolves both:

1. `claude plugin marketplace add Mikhil1990/sdlc-agent-loop-marketplace` +
   `claude plugin install sdlc-agent-loop@…` (the manifest's `git-subdir` source into
   `claude_plugin/`), and
2. `pip install "agent-platform @ git+…@<release-tag>"` (the package at the repo root).

The marketplace repo (`Mikhil1990/sdlc-agent-loop-marketplace`) stays **separate and private**,
carrying only `.claude-plugin/marketplace.json` and a pinned release reference — so it is still
true that the *marketplace* repo grant does not by itself expose source. What changes from
ADR 0052 §1 is that the *package + plugin source* grant an org now also receives **is** read
access to the whole monorepo, not a carved-out subset.

### What becomes org-readable

`agent_core/`, `agent_monitoring/`, `cloud_deployment/`, `claude_plugin/`, `scripts/`, and the
entire `docs/` tree (constitution, decisions, status ledgers, specs, vision). This is **read**
access to a private repo for a contracted, connected organization — not a public release, and
not open-sourcing (ADR 0033's threshold is unaffected; the project is not world-readable).

## Rejected alternatives

- **Build-and-mirror to an isolated distribution repo.** A release step copies the built package
  (sdist/wheel or source subtree) and `claude_plugin/` into a second private repo the org is
  scoped to. Keeps `agent_monitoring` / most of `docs/` unexposed. Rejected for R2 — it is real
  release machinery and a second drift surface for no benefit while distribution is to a handful
  of hand-onboarded orgs. **This is the natural next step if org-readable monorepo scope becomes
  a problem** (a competitor org, a compliance requirement).
- **Private package index (PyPI-compatible) + plugin-only distribution repo.** Rejected — ADR 0052
  §2 already rejected a package index; standing one up privately is the same operational cost as
  the mirror with fewer of its benefits.
- **Keep ADR 0052 §1 as written and treat the contradiction as a spec bug.** Rejected — the
  mechanism ADR 0052 itself chose (git-ref install, `git-subdir` manifest source, no vendoring)
  *entails* monorepo read access; the assertion was the error, not the spec.

## Consequences

- **R2 tasks 02–03 proceed as written** — one org-scoped git credential grants marketplace +
  package resolution; the clean-machine verification container provisions exactly that.
- **Onboarding a connected org now includes granting monorepo read access** (a GitHub collaborator
  invite, org team, or a read-scoped deploy token). This should be reflected wherever org
  onboarding is documented for the hosted product.
- **A decision to open-source (ADR 0033 threshold met) supersedes this** — at that point the
  monorepo is public and the access grant is moot.
- **If the org-readable scope becomes unacceptable**, implement the build-and-mirror alternative
  above as its own unit; this ADR is superseded then, not edited.
- **`docs/status/plugin-packaging.md` and the spec's Verified Decisions (VD8)** record the
  operational shape.
