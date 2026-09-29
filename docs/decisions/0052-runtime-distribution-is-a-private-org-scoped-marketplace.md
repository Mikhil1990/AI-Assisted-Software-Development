# 0052. The runtime distribution is a private, org-scoped plugin marketplace; the package installs from a pinned Git ref

**Status:** Accepted
**Date:** 2026-08-30
**Builds on:** [0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md)
(the plugin is the runtime the hosted product orchestrates),
[0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
(local execution is *provisioned to an organization*, not sold as a standalone tool),
[0032](0032-all-surfaces-authenticate-through-the-hosted-app.md)
(every surface signs in through the hosted app; a published plugin still requires a web-app login).
**Amends the framing of:** [0008](0008-local-first-distribution-via-claude-code-plugin.md)
(“an install, not a deployment” — the install is now from a private marketplace, gated on org access).
**Unblocks:** unit **R2** — spec
[phase-b/16](../constitution/specs/phase-b/16-publish-runtime-distribution/spec-plan.md) can be
written against a decided distribution shape. Also removes the *why* behind unit **R1**’s dependency
gap (build systems that cannot resolve an unpublished local package).

## Context

The Claude Code plugin (`sdlc-agent-loop`, `claude_plugin/`, `v0.5.0`) has never been published.
Its six skills are “native” wrappers that shell out to `agent-cli`, which is the `agent-platform`
Python package (`pyproject.toml`, `name = "agent-platform"`, `v0.1.0`) — **not on PyPI or any other
index**. `claude_plugin/README.md` states the prerequisite as *“from the repo root,
`uv pip install -e .`”*: the plugin is inert without a local checkout of this repository.

[ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) turned this from an
unbuilt item into a **gap against a decision** — a runtime the product provisions to an org cannot
require every developer to clone a private monorepo. Two things had to be decided to close it, and
they had real alternatives:

1. **How `agent-platform` becomes resolvable off a developer’s machine** with no checkout.
2. **Where the plugin is published from**, given the monorepo is private (`license: UNLICENSED`)
   and the 2026-08-10 direction-wedge decision explicitly deferred open-sourcing *“until the wedge
   has real users”* — a threshold ([ADR 0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md))
   not yet met.

## Decision

### 1. The plugin is published through a private, org-scoped Claude Code marketplace

Distribution is a **private plugin marketplace** — a git repository carrying
`.claude-plugin/marketplace.json` that lists `sdlc-agent-loop` — to which a **connected
organization is granted read access** as part of its connection to the hosted platform
([ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)). A developer
installs with `claude plugin marketplace add <repo>` then `claude plugin install sdlc-agent-loop@<marketplace>`.

- **No public GitHub repo, no `claude-community` marketplace submission, and no open-sourcing of the
  monorepo** in this unit. Each of those makes `agent_core`, `agent_monitoring`, `cloud_deployment`
  and the full constitution world-readable — a decision the 2026-08-10 review deferred and ADR 0033
  gates on a customer that does not yet exist.
- The marketplace repo is **separate from this monorepo** so granting an org access to the
  distribution never grants access to platform source. Whether it is itself public (manifest only,
  pointing at a private plugin source) or private is an implementation choice for the spec; the
  **plugin source** and `agent-platform` stay access-gated either way.
- `claude_plugin/` in this monorepo **remains the source of truth**. The marketplace repo carries
  the manifest and a pinned reference to a release, produced by the release step — it is not
  hand-maintained plugin content.

### 2. `agent-platform` installs from a pinned Git ref, not PyPI

`agent-cli` is made installable as
`pip install "agent-platform @ git+https://github.com/<org>/<repo>@<tag>"` against a **tagged
release**, resolving over the same org-scoped git access as the marketplace. **Not published to
PyPI**: a public index entry re-exposes the package name and release history the private-distribution
decision just chose to withhold, and it commits a pre-customer project to a public release cadence
and namespace it does not need. A PyPI (or private-index) publish is a later unit if a customer
requires it.

This is also the concrete fix for unit **R1**’s dependency gap: the cloud build systems
(`cloud_deployment/README.md`’s GCP / AWS / Azure packaging notes) can resolve `agent-platform` from
the same pinned ref instead of vendoring.

### 3. The plugin and the package release as a locked pair

A release is **one git tag** that fixes both `claude_plugin/.claude-plugin/plugin.json`’s `version`
and the `agent-platform` version installed by the plugin’s documented prerequisite. The marketplace
manifest points at that tag; the SKILL prerequisite text pins that tag. The skills call specific
`agent-cli` subcommands (`context`, `plan-context`, `apply-patch`, `report-run`), so a version skew
between the plugin and the package is a broken skill — the pairing is enforced by the release
process, not left to the installer.

## Rejected alternatives

- **Public GitHub repo (`claude plugin add github:<org>/<repo>`) / `claude-community` submission.**
  Rejected — requires the monorepo be public; contradicts the 2026-08-10 open-source deferral and
  ADR 0033’s unmet threshold. Revisit if and when the project open-sources.
- **Split a dedicated *public* distribution repo (plugin + agent_core only) now.** Rejected *for this
  unit* — it still publishes real platform source (the six agents) ahead of the ADR 0033 gate, and
  carries an ongoing sync cost between two repos. The private-marketplace shape reaches the same
  “installable without the monorepo” outcome without that exposure. This remains the natural next
  step if the project later goes public.
- **Publish `agent-platform` to PyPI.** Rejected — Decision 2. Namespace + release-history exposure
  and a public cadence commitment, for no gain over a pinned Git ref while distribution is
  org-scoped.
- **Vendor `agent_core` into the plugin.** Rejected — duplicates the package inside every plugin
  release, drifts from the monorepo, and still ships the source it was meant to protect.
- **Independent plugin / package versioning.** Rejected — Decision 3. A skew is a broken skill.

## Consequences

- **Unit R2 is buildable (Mode A → Mode B).** Spec
  [phase-b/16](../constitution/specs/phase-b/16-publish-runtime-distribution/spec-plan.md), three
  task files: (01) `plugin.json` `--strict` conformance + the marketplace manifest; (02)
  `agent-platform` resolvable from a pinned Git ref + SKILL/README prerequisite rewrite; (03)
  clean-machine end-to-end verification + the release tag.
- **A published plugin requires a hosted account.** Per
  [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) the skills already expect
  `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` (unit P2, built); R2 documents PAT setup as a
  prerequisite and does not add an anonymous path. Transient-outage resilience is P2’s fail-open
  spool only.
- **Prerequisites are documented, not bundled.** A working install still needs a Python environment
  with `uv`, the `codebase-memory-mcp` binary, Claude Code itself, and a target repo onboarded via
  `agent-cli deploy`. R2 writes these down and adds a preflight check; it does not build an installer
  framework (`99-execution-enforcement.md` anti-bloat).
- **[Open question #1](../vision/open-questions.md) (monetisation) is unchanged** — this decides the
  *mechanism* of distribution (private, org-scoped), not price or tiering.
- **Does not decide:** open-sourcing the project, a public package index, a second coding-tool
  plugin (Cursor/Codex — ADR 0031 parity is satisfied via `agent-cli`), or an install wizard.
- **`docs/status/plugin-packaging.md`** is updated by the R2 implementation to describe the private
  marketplace + pinned-ref install as the publish path, replacing its “push to a public GitHub repo”
  paragraph.

## Amendment (2026-09-08) — §1's marketplace/monorepo separation is amended by ADR 0054

[ADR 0054](0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md) grants
connected orgs read access to this monorepo so the marketplace and the pinned-ref install resolve — the
"never grants access to platform source" clause of §1 no longer holds. The private, org-scoped
marketplace mechanism and the pinned-git-ref install are unchanged.

## Amendment (2026-09-29) — the vehicle is amended by ADR 0228

[ADR 0228](0228-distribution-is-a-public-marketplace-repo-plus-a-release-attached-wheel.md) makes the marketplace
repo public (plugin tree only) and ships the CLI as a release-attached wheel instead of a pinned git ref. The
matched-pair tagging (§3) is unchanged; the source repo stays private.
