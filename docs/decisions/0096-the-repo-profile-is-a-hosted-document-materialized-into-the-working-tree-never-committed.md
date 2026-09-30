# 0096. The repo profile is a hosted document per repo connection, materialized into the working tree and never committed

**Status:** Accepted — **built** (unit D9 complete 2026-09-06, spec phase-d/18); §1 amended by [ADR 0231](0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md) §3 (the profile is one page of the repo docs set; §2–§7 stand)
**Date:** 2026-09-05
**Narrows:** [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
— its Decision 2 (no ratification machinery for customer-authored documents) is *extended* to a
document **we** author, on different grounds; and its "nothing reads `doc_mirror_files` yet, by
design" line is **retired** — the mirror becomes the subtraction set for the drafting pass.
**Consumes:** [ADR 0095](0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)
(per-repo `build_command` / `test_command`). **Unit D9 does not re-decide that field shape.**
**Applies without amending:** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the hosted app still never executes), [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
(nothing may be reachable through one vendor's plugin only),
[ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) (a monorepo onboarded twice is two
connections), [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
(one git path, local-first).
**Reverses a written thesis:** [knowledge-placement.md](../vision/knowledge-placement.md)
§ *Hosted desk, git filing cabinet* — git is source of truth for **code only**, not for the repo
constitution. Reconciled in that file 2026-09-05.
**Scopes:** unit **D9**; spec [phase-d/18](../constitution/specs/phase-d/18-repo-profile/spec-plan.md).

## Context

A level-2 (per-repo) session already receives four things: the version-stamped hand-off from the
product brain ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)),
the per-repo code index, the hosted product how-to, and the repo's own documentation (in the checkout,
and mirrored in `doc_mirror_files`). Subtract all four and a small, specific residue remains: **the
real build/test invocation, its preconditions, the local rules that rank or forbid what an index can
only enumerate, and the exit code that means done.** That residue is what this document holds.

The 2026-09-05 repo-document brainstorm (docs lane, stream `agent-context`; recorded in
[status/agent-context.md](../status/agent-context.md)) established the content and structure from
external evidence, and the user then decided the **placement**: the document is **hosted**, not
written into the customer's git. Both halves are inputs here; this ADR is where they become binding.

**The measured harm the structure is built against** is redundancy, not size. An evaluation of
`AGENTS.md` files (ETH Zürich, [arXiv 2602.11988](https://arxiv.org/abs/2602.11988)) found no
statistically significant success improvement and >20% added inference cost, with generated files
highly redundant with existing repo docs — and the same generated files **improved results by +2.7%
once those docs were removed**. Naming the actual tool works reliably (`uv` mentions moved usage from
<0.01 to 1.6 per instance); repository overviews measurably did not help navigation. A separate
factorial study over 1,650 sessions ([arXiv 2605.10039](https://arxiv.org/abs/2605.10039)) found
**null** effects for file size, instruction position, file architecture and contradictions in
adjacent files. Human-written files were the only variant with a positive point estimate.

## Decision

### 1. The artifact is a hosted object per `repo_connection`, called the **repo profile**

One per connection. Not per `scan_root`: `repo_connections` carries exactly one `scan_root`, and
[ADR 0095](0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md) keys
per-repo build/test to `repositories[i].url` — a repository, not a subdirectory. A monorepo shared by
two teams is onboarded twice and gets two profiles, which is
[ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) working as designed, not a defect.

**This is not a new subsystem.** `repo_connections.product_rules_override` already stores a document
body on the connection, and `RepoOnboarder.materialize` already writes it into the checkout. That is
already the mechanism this decision asks for, carrying the wrong contents under the wrong name. The
change is a **rename plus new contents plus a new destination path** — not a build.

### 2. Five sections, ~80 lines, and nothing else

| # | Section | Origin | ~Lines | Content |
|---|---|---|---|---|
| 0 | **Header** | generated | 5–6 | Product, repo, connection id, URL of the hosted how-to and brain, date + SHA of the last index build, and the precedence paragraph (§7) |
| 1 | **Commands** | authored, tool-seeded | ~10 | Exact install / build / test / *one* test / lint / typecheck invocations |
| 2 | **Before those work** | authored | ~5 | Services to start, env vars, fixtures, containers |
| 3 | **Only true here** | authored | ~15 | Conventions an index cannot rank; deprecations, dead trees, generated paths |
| 4 | **Do not touch** | authored | ~8 | Generated dirs, vendored trees, files under an external contract |
| 5 | **Verify** | authored | ~4 | The one command whose exit code means done in this tree |

**No `BEGIN/END GENERATED` markers.** A hosted document has no behind-our-back hand-edit to protect
against; the marker machinery this repo uses for its own generated views is not needed and is not
added. Section order and length are **authoring hygiene, not measured effect** — the factorial study
is null on all four structure variables, and no task may treat them as load-bearing.

**It names no block, no seam, no seam identifier and no consumer.** Those arrive current and
version-stamped in the hand-off, and `block_realizations` already maps block ↔ connection ↔ path
([ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)).
An **intra-tree** boundary ("`services/` must not import `routes/`") is an ordinary local convention
and belongs in section 3; a `product_seams` row never does. It also carries **no folder layout** and
**no `file:line` inventory** — the index has those, and overviews were measured not to help.

### 3. Drafted by subtraction against `doc_mirror_files`

The drafting pass is an input-gated LLM pass in the execution runtime, reusing the built pattern of
[ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md), with
one added instruction: **anything already stated in a mirrored file is excluded and replaced by a
one-line pointer to that file's path.** Deriving *from* the mirror would maximise exactly the thing
the evidence identifies as harmful. `doc_mirror_files` gets its first real consumer.

`DOC_MIRROR_TOPLEVEL_PREFIXES` in `agent_core/agents/onboarding.py` gains **`agents`** and **`claude`**
so a root `AGENTS.md` / `CLAUDE.md` is visible to the mirror at all — both are needed twice over, for
the subtraction set and for the contradiction check in §7. **Accepted gap, recorded:** `.cursorrules`
and similar extensionless files cannot be caught, because `DOC_MIRROR_EXTENSIONS` is an allowlist and
widening it would let arbitrary non-documentation text into the mirror.

### 4. Versioned, not signed; never ratified

Content-hash versioning, the same row shape `baseline_sections` and `doc_mirror_files` already use.
**No signature, no `ratified_against_version`, no staleness state, no approval gate.** Ratification is
refused for a reason that is now the *opposite* of ADR 0075's: not because the document is the
customer's, but because a human gate in front of correcting a wrong test command directly contradicts
§5, and because the freshness signal here is **executable** — see
[ADR 0098](0098-repo-profile-staleness-is-an-invocation-failure-signal-riding-existing-runs.md).

### 5. The customer edits it freely in the web app, with no approval gate

This is the decision that buys the measured effect: human-written context files were the only variant
with a positive point estimate; tool-generated ones were slightly negative. **Free editing is what
converts a drafted file into a human-written one**, and it makes the most urgent edit — a wrong test
command — a thirty-second fix rather than a queue item. No `approvals` row is created for an edit, and
none may be added later without superseding this ADR.

### 6. It is materialized into the working tree per run at `.sdlc-agent/AGENTS.md`, and never committed

A **hidden folder**, dot-prefixed so it does not appear in ordinary listings and effectively cannot
collide with a real source folder. **Collision suffix rule, exactly:** if `.sdlc-agent/` already
exists in the tree and was not created by this runtime, use `.sdlc-agent-vyomgrid/`; if that exists
too, append `-2`, `-3`, … until free. The chosen name is recorded on the run so the plugin and the
staleness check address the same path. **We never `git add`, never commit, never push.** The runtime
writes it and the tree keeps it as an untracked artifact.

The file inside is named **`AGENTS.md`** — the convention every coding tool already recognises, which
is safe here precisely because it lives inside our own folder and therefore never collides with
theirs. **We do not render a `CLAUDE.md`.** It would be vendor-specific against
[ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md), it would collide
with a file customers commonly have, and §7 already reaches Claude Code without it.

### 7. Their file loads, ours supersedes, and a real contradiction goes to a human who fixes *their* file

A repo's own `AGENTS.md` / `CLAUDE.md` is **read and mirrored, never written.** Auto-loading it is
baked into the coding tools and cannot be suppressed from our side; what we control is injecting ours
and stating precedence in it. So:

- **Authoritative, not exclusive.** Theirs is still read — the measured harm was redundancy, not their
  content, and a repo's own file may carry true local facts we never derived. Ours is drafted with
  theirs subtracted, so overlap should be rare by construction.
- **Ours wins.** The header carries a precedence paragraph saying so in the file itself, because that
  is the only place a coding tool will read it.
- **A genuine contradiction is surfaced to a human, who updates their own repository.** We never write
  it. This partially recovers the reach the hosted decision gives up: a developer working outside a
  platform session reads their own file, and we have been nudging them to keep it true.
- **The nudge must be rare.** It fires only on a genuine contradiction — their file names a command
  ours knows to be wrong — and **never** on "ours has more detail". A notice that fires every run
  becomes wallpaper, which is the same fatigue effect that leaves roughly 63% of bot-authored pull
  requests unmerged.

**Materialization is the tool-neutral base path**, and it is what
[ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) requires: the file
is on disk for whichever coding tool the customer runs. The Claude Code plugin adds an affordance on
top — a `SessionStart` hook that points the session at the materialized path, plus one precedence line
in each `SKILL.md`. `claude_plugin/` carries only `skills/` today, so this adds its first hook. **No
capability may exist only in that hook.**

## Rejected alternatives

- **Write the file into the customer's git** (the pre-decision recommendation). Rejected by the user
  2026-09-05. It needs push scope we do not have and now do not want, it makes recurring bot pull
  requests a design constraint, and it puts a document we author under the customer's version control
  where our only correction path is another pull request.
- **Name blocks and seams in the file.** Rejected — a per-repo copy of the roster in every tree is
  `catalog-info.yaml`, whose staleness is the most-documented developer-portal failure mode. It forks
  on every §05 version bump, and a level-2 session trusting a stale seam contract is **worse than no
  file**.
- **Sign the profile like a brain section.** Rejected — it would duplicate `baseline_sections`'
  ratification machinery, and it would create a third mandatory human touchpoint against
  [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)'s cap of
  two.
- **One profile per `scan_root`.** Rejected — no evidence supports it: a connection has one
  `scan_root`, and ADR 0095's per-repo answers are keyed by URL.
- **Render a one-line `CLAUDE.md` too.** Rejected — vendor-specific, collides with a file customers
  commonly have, and redundant with §7.
- **Derive the profile *from* the mirror.** Rejected — that maximises redundancy, the one thing the
  evidence names as harmful.
- **Retire `product_rules_override` and build a new store.** Rejected — the column already is the
  mechanism; renaming and retargeting is strictly cheaper than a migration to an equivalent shape.

## Consequences

- **A migration renames `repo_connections.product_rules_override`** and its two store functions, and
  the SPA's `has_product_rules_override` checklist row in `Settings/OnboardingPanel.tsx` renames with
  it. `STARTER_PRODUCT_RULES_TEMPLATE` is replaced by the five-section template.
- **`RepoOnboarder.materialize` changes its write target** from
  `constitution/product/product-rules.md` to the collision-resolved `.sdlc-agent/AGENTS.md`, and stops
  being conditional on `not local_checkout` — a local checkout is exactly the case that needs it.
- **`ProductRules` is retargeted and simplified** — see
  [ADR 0097](0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md)
  § 3, which owns that change because it also removes the parse-check call site.
- **`docs/constitution/product/product-rules.md`'s seven-section starter splits by destination:**
  §1 overview + §6 guardrails become the hosted product how-to; §2 layout + §4 data + §5 API + §7
  change-impact hints become profile section 3; §3 knowledge map **dies** (it describes *our* indexes).
- **A developer working in their own checkout without our runtime sees nothing we wrote.** Stated once,
  accepted. Tool-neutrality is unaffected — our runtime serves whichever coding tool — but reach
  outside a platform session is given up deliberately, and §7's nudge is the only partial recovery.
- **Unit X3 still gates a private repo**: `RepoOnboarder._clone` runs a bare `git clone --depth 1` with
  no credential injection, so a private repo cannot be onboarded at all. **Push scope is needed
  nowhere** — the larger half of that original blocker is gone.
- **`docs/help/onboarding.md` gains the repo-profile step** and stops describing a rules file pasted
  into a clone.
