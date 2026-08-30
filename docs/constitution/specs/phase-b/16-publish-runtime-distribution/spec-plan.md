# Spec Plan — Publish the Runtime Distribution

**Unit:** [R2](../../../../roadmap/unit-catalog.md#r2--publish-the-runtime-distribution) · **Track R — Runtime & reach** · **Stream:** `deployment`
**Status:** `partial` · 2026-08-30 · unit R2 · tests 152 · Mode B: `tasks/01`+`tasks/02` built and verified. `tasks/03` **release + install half done** — locked-pair tag **`v0.6.0`** (commit `5624be9`) cut and pushed; private marketplace repo `Mikhil1990/sdlc-agent-loop-marketplace` published (`source.ref` → `v0.6.0`, `source.sha` pinned); verified on a clean `python:3.12-slim` container with **no repo checkout**: `claude plugin marketplace add`/`install` (→ plugin `0.6.0`), `pip install "agent-platform @ git+…@v0.6.0"` (→ `agent_core` `0.6.0`, subpackages + `prompts/` import), `agent-cli doctor` (per-prereq FAIL / all-OK), `agent-cli report-run` → run in `GET /api/runs` with `initiated_by` (backend = local `agent-cli serve` + minted PAT). Blocker caught + fixed: a stale committed `build/` tree poisoned the wheel (now `.gitignore`d). `tasks/03` **onboard + real skill-run half deferred to a new unit** — `agent-cli deploy` can't run no-checkout (shells to `scripts/bootstrap_repo.py`, not in the wheel) and still carries the fork / synthetic-breaking-change demo scaffolding; retiring it and routing the connected-org path through `agent-cli onboard-repo` (Job A only) needs an ADR. [ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) + [ADR 0054](../../../../decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md) (orgs get monorepo read access — VD8). No migration; `agent_core` change limited to the `__version__` string.

---

## Start here

**What this spec does.** Makes the six-skill Claude Code plugin (`sdlc-agent-loop`) installable and
runnable **without a checkout of this monorepo**, by:

1. bringing `claude_plugin/.claude-plugin/plugin.json` into `claude plugin validate --strict`
   conformance and adding a **private plugin marketplace manifest** (`tasks/01`);
2. making the `agent-platform` package (`agent-cli`) resolvable from a **pinned Git ref** and
   rewriting every “prerequisite” instruction that currently says `uv pip install -e .` (`tasks/02`);
3. verifying the whole thing end to end on a **clean machine** and cutting the paired release tag
   (`tasks/03`).

**Why it exists.** [ADR 0031](../../../../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
makes local execution something the platform *provisions to an organization*. Today the plugin is
inert without cloning a private monorepo (`claude_plugin/README.md` § Prerequisites), which is a gap
against that decision, and the unpublished `agent-platform` package is also *why* unit R1’s cloud
build systems cannot resolve dependencies (`cloud_deployment/README.md`).

**The decisions are all closed** (§ Verified Decisions + [ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md)).
Do not re-open them. In particular: **no public GitHub repo, no `claude-community` submission, no
open-sourcing, no PyPI publish** (ADR 0052 §1–2) — the alternative branch of each is the cheap one a
coding model will reach for, and each re-exposes source the private-distribution decision withheld.

| Task | Session ends with | Stream |
|---|---|---|
| [01 — manifest & marketplace conformance](tasks/01-manifest-and-marketplace-conformance.md) | `claude plugin validate --strict` on `claude_plugin/` exits 0; a `.claude-plugin/marketplace.json` lists `sdlc-agent-loop`; `claude plugin marketplace add <local path>` + `claude plugin install sdlc-agent-loop@<marketplace>` succeed against a local checkout. `uv run pytest` unchanged (no Python change expected). | `deployment` |
| [02 — package resolvable without a checkout](tasks/02-package-resolvable-without-checkout.md) | In a fresh virtualenv with **no repo checkout**, `pip install "agent-platform @ git+<url>@<tag-or-branch>"` then `agent-cli --help` works. Every SKILL.md + `claude_plugin/README.md` + `cloud_deployment/README.md` prerequisite line that said `uv pip install -e .` now names the pinned-ref install and the real prerequisites (Python+`uv`, `codebase-memory-mcp`, `AGENT_PLATFORM_*`). `uv run pytest` at or above baseline. | `deployment` |
| [03 — clean-machine verification & release](tasks/03-clean-machine-verification-and-release.md) | On a clean container with only the documented prerequisites installed: the marketplace is added, the plugin installs, `agent-platform` installs from the pinned ref, `agent-cli deploy` onboards a throwaway public repo, one skill (`change-impact`) produces its impact report, and the run reaches `GET /api/runs` (or is spooled per ADR 0044). The release is **one git tag** fixing both `plugin.json` `version` and the installed `agent-platform` version. | `deployment` |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. Runbook records **145 passed** (2026-08-30). Two parallel sessions (P5 `phase-d/09` `tasks/03`,
S3 `phase-b/15`) may land first and shift it — confirm your number and say so if it differs. This
spec expects **no Python source change**, so your after-count should equal your before-count.

---

## Review Notes

Read these now, not at review time — each passes a naive reading of the success criteria.

1. **“Publish” does not mean a public repo.** ADR 0052 §1: the distribution is a **private,
   org-scoped marketplace**. A task that opens a public GitHub repo, submits to `claude-community`,
   flips the monorepo to public, or changes `license` to an open-source SPDX id has taken the
   rejected branch. `license` becomes a valid SPDX **proprietary** expression (e.g.
   `LicenseRef-Proprietary`) for `--strict`, not `MIT`/`Apache-2.0`.
2. **`agent-platform` is installed from a Git ref, never published to PyPI** (ADR 0052 §2). Do not
   add a `twine`/`build`-and-upload step, a `__token__` PyPI credential, or a
   `Trusted Publishing` workflow. The deliverable is that `pip install "agent-platform @ git+…"`
   resolves — which it largely already can; the work is pinning it and rewriting the docs.
3. **`claude_plugin/` stays the source of truth.** The marketplace manifest carries metadata and a
   pinned release reference; it does not carry a copy of the SKILL.md files. If the plan starts
   duplicating skill content into a second location, stop.
4. **The plugin and package version as a locked pair** (ADR 0052 §3). One tag. `plugin.json`
   `version` and the `agent-platform` version the SKILL prerequisites pin must match at release.
   Do not bump one without the other.
5. **A published plugin requires a hosted account** (ADR 0032, ADR 0044). The skills already read
   `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` (unit P2, built). This spec **documents** that
   prerequisite; it does not add an anonymous/offline mode. The only offline tolerance is P2’s
   existing fail-open spool for a transient outage mid-run.
6. **Prerequisites are documented, not bundled.** A preflight check command or a short
   `scripts/` helper is in scope; an installer framework, a Docker image shipped as a product
   artifact, or vendoring `codebase-memory-mcp` is not (`99-execution-enforcement.md` anti-bloat,
   ADR 0052 consequences).
7. **No `agent_core` logic change.** If making `agent-cli` resolvable requires editing anything
   under `agent_core/` beyond packaging metadata (`pyproject.toml`, a `MANIFEST.in`, `__init__`
   version string), that is a seam and needs raising — it is not expected.
8. **`claude plugin validate --strict` is the literal gate**, run against `claude_plugin/`. Its
   exit code is the evidence — paste it. “The manifest looks right” is not verification.

---

## Problem

`claude_plugin/.claude-plugin/plugin.json` is a minimal manifest (`name`, `version`, `description`,
`author`, `repository`, `license: "UNLICENSED"`). It has never been run through
`claude plugin validate --strict`, there is no marketplace manifest, and the plugin has never been
published anywhere.

Worse, the plugin cannot function on its own: its six skills shell out to `agent-cli`, which is the
`agent-platform` package (`pyproject.toml`, unpublished). `claude_plugin/README.md` § Prerequisites
tells the user to run `uv pip install -e .` from a repo checkout. So “install the plugin” today
implicitly means “clone this private monorepo first”.

[ADR 0031](../../../../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
made that a defect against a decision; [ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md)
settled the shape of the fix.

---

## Planned Scope

| # | Requirement | Status | Note |
|---|---|---|---|
| 1 | `plugin.json` passes `claude plugin validate --strict` (SPDX-valid proprietary `license`, `repository`/`author` in an accepted shape, any `--strict`-required fields added) | ❌ Not built | Task 01 |
| 2 | `.claude-plugin/marketplace.json` listing `sdlc-agent-loop`, installable via `claude plugin marketplace add` + `claude plugin install` | ❌ Not built | Task 01 |
| 3 | `agent-platform` installable from a pinned Git ref (`pip install "agent-platform @ git+<url>@<tag>"`) with no checkout | ❌ Not built | Task 02 — largely works already; pin + verify |
| 4 | Every `uv pip install -e .` prerequisite line (6× SKILL.md, `claude_plugin/README.md`, `cloud_deployment/README.md`) rewritten to the pinned-ref install + the real prerequisite list | ❌ Not built | Task 02 |
| 5 | A preflight check (`agent-cli doctor` or a `scripts/` helper) that reports missing prerequisites (`codebase-memory-mcp`, `AGENT_PLATFORM_*`, an onboarded repo) | ❌ Not built | Task 02 — minimal, no framework |
| 6 | Clean-machine end-to-end verification: marketplace add → plugin install → package install → `agent-cli deploy` → one skill run → run reaches `GET /api/runs` | ❌ Not built | Task 03 |
| 7 | Paired release tag fixing `plugin.json` `version` + `agent-platform` version; `plugin-packaging.md` updated to the new publish path | ❌ Not built | Task 03 |
| 8 | Public GitHub repo / `claude-community` submission / open-sourcing / PyPI publish | ❌ Out of scope | ADR 0052 §1–2 — rejected, not deferred-within-this-unit |
| 9 | A second coding-tool plugin (Cursor, Codex) | ❌ Out of scope | ADR 0031 parity satisfied via `agent-cli`; separate unit if a customer needs it |
| 10 | An install wizard / shipped Docker product image / bundled `codebase-memory-mcp` | ❌ Out of scope | Anti-bloat; ADR 0052 consequences |

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| Plugin manifest | `claude_plugin/.claude-plugin/plugin.json` | Edited in place for `--strict` — not regenerated |
| Six SKILL.md files | `claude_plugin/skills/*/SKILL.md` | Prerequisite lines rewritten; skill bodies untouched |
| Plugin README | `claude_plugin/README.md` § Prerequisites | The canonical prerequisite list this spec corrects |
| Package metadata | `pyproject.toml` (`[project]`, `[project.scripts] agent-cli`) | May gain `[project.urls]` / version-string wiring; **no dependency or code change** |
| Cloud packaging notes | `cloud_deployment/README.md` (GCP / AWS / Azure “known packaging gap” sections) | Updated to point at the pinned Git ref (closes R1’s stated cause) |
| Hosted-run reporting env vars | `AGENT_PLATFORM_API_URL`, `AGENT_PLATFORM_PAT` (unit P2 / [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)) | Documented as a prerequisite; the preflight check verifies presence |
| `agent-cli` subcommand surface | `agent_core/cli.py` (`context`, `plan-context`, `apply-patch`, `report-run`, `deploy`) | The skill↔package contract the locked-pair release protects |
| Publish-path doc | `docs/status/plugin-packaging.md` | Rewritten by Task 03 to describe the private marketplace + pinned-ref install |

---

## Infra / Operational Requirements

- **A private git repository for the marketplace manifest**, to which a connected org is granted read
  access (ADR 0052 §1). Whether it is a new repo or a path published from an existing private repo is
  an implementation choice; the plugin **source** and `agent-platform` stay access-gated regardless.
- **Git access for `pip install git+…`** — the same org-scoped credential (deploy key or token) that
  grants marketplace access resolves the package ref. No separate mechanism.
- **A clean verification environment** for Task 03 — a container or fresh VM with only the documented
  prerequisites, no repo checkout, no editable install.
- **No new hosted infrastructure.** The hosted backend (`app.vyomgrid.com`) is unchanged; this spec
  only makes the runtime that talks to it installable.

---

## Risks

| Risk | Mitigation |
|---|---|
| `claude plugin validate --strict` requires fields or shapes not documented here (the CLI version in the environment is the authority) | Task 01 runs it first and fixes exactly what it reports; the criterion is the exit code, not a guessed field list |
| A coding model takes the rejected cheap branch (public repo / PyPI / open-source) because it is the well-trodden path | § Review Notes 1–2 name each explicitly; ADR 0052 records the rejected alternatives |
| `pip install git+…` against a private repo fails in the verification container for lack of credentials | Task 03’s container provisions the same org-scoped git credential the marketplace uses; a credential-less failure is a documentation bug to fix, not a reason to fall back to PyPI |
| The parallel P5/S3 sessions shift the pytest baseline or the next free ADR number | Confirm the baseline before editing; ADR is **0052** — flag a collision if a parallel session also took it |
| “No local checkout” still needs `codebase-memory-mcp` + a Python env, so the win is partial | Scope is explicit: the plugin no longer needs *this repo’s* checkout; the remaining prerequisites are documented and preflight-checked, not eliminated (ADR 0052 consequences) |

---

## Implementation Plan

| # | Step | Task file |
|---|---|---|
| 1 | Run `claude plugin validate --strict claude_plugin/`; record the output | 01 |
| 2 | Fix `plugin.json`: SPDX-valid proprietary `license`, `repository`/`author` in an accepted shape, add any `--strict`-required fields (`keywords`, `homepage`, …); re-run until exit 0 | 01 |
| 3 | Author `.claude-plugin/marketplace.json` (or the agreed marketplace-repo layout) listing `sdlc-agent-loop` with a pinned source reference | 01 |
| 4 | Verify locally: `claude plugin marketplace add <path>` + `claude plugin install sdlc-agent-loop@<marketplace>` + `claude plugin validate --strict` | 01 |
| 5 | Confirm `pip install "agent-platform @ git+<url>@<ref>"` resolves in a fresh venv with no checkout; add `[project.urls]` / version wiring in `pyproject.toml` if needed (metadata only) | 02 |
| 6 | Rewrite the prerequisite lines: 6× `claude_plugin/skills/*/SKILL.md`, `claude_plugin/README.md`, `cloud_deployment/README.md` — pinned-ref install + real prerequisites (Python+`uv`, `codebase-memory-mcp`, `AGENT_PLATFORM_API_URL`/`_PAT`, an onboarded repo) | 02 |
| 7 | Add a minimal preflight check (`agent-cli doctor`, or `scripts/check_runtime_prereqs.py`) reporting each missing prerequisite; wire a one-line pointer to it from the plugin README | 02 |
| 8 | `uv run pytest` — confirm unchanged (no Python logic touched) | 02 |
| 9 | Clean container: install prerequisites, `claude plugin marketplace add` the private marketplace, `claude plugin install`, `pip install` the package from the pinned ref | 03 |
| 10 | In that container: `agent-cli deploy --repo-url <throwaway public repo>`, run `/sdlc-agent-loop:change-impact` (or the native script) on a diff, confirm the impact report is produced | 03 |
| 11 | Confirm the run reaches `GET /api/runs` with `initiated_by` populated, or is written to `~/.agent-platform/spool/runs.jsonl` if the backend is unreachable (ADR 0044) | 03 |
| 12 | Cut the paired release tag; point `marketplace.json` + the SKILL prerequisites at it; update `docs/status/plugin-packaging.md` publish-path section | 03 |
| 13 | Close-out: `docs/status/phase-b-implementation-log.md` entry, `docs/status/deployment.md` dated entry, flip this Status line, `specs/README.md` row 16, `unit-catalog.md` R2 status; `map/` — `05-surface-map.md` if a `doctor` subcommand was added, `03-runtime-flows.md` if the install flow is tracked there | 03 |

---

## Decisions Required Before Implementation

**All decisions this spec owned are answered** (2026-08-30 decision session — see
[direction-wedge.md](../../../../status/direction-wedge.md) and
[ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md)).
Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Does R2 also make the `agent-platform` Python package distributable, or only the plugin?~~ | **RESOLVED** — both; the plugin is inert without `agent-cli`, and the done-condition (“runs … no local checkout”) forces it (VD1) |
| 2 | ~~How is `agent-platform` resolved off-machine — PyPI, a private index, a pinned Git ref, or vendored?~~ | **RESOLVED** — pinned Git ref; **not** PyPI ([ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §2) |
| 3 | ~~Publication channel / repo visibility — public GitHub repo, `claude-community` marketplace, a split public distribution repo, or private/org-scoped?~~ | **RESOLVED** — private, org-scoped marketplace; no open-sourcing ([ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §1) |
| 4 | ~~Do the plugin and the package version independently or as a locked pair?~~ | **RESOLVED** — locked pair, one release tag ([ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §3, VD2) |
| 5 | ~~Does the published plugin work without a hosted account?~~ | **RESOLVED** — no; a web-app login / PAT is a prerequisite ([ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md), VD3) |
| 6 | ~~Does R2 ship an installer/bootstrap for the non-plugin prerequisites?~~ | **RESOLVED** — documented + a minimal preflight check only; no installer framework (VD4) |
| 7 | ~~What is the done-condition’s “runs from its published source” verified against?~~ | **RESOLVED** — a clean container, one end-to-end `change-impact` run reaching `GET /api/runs` (VD5) |
| 8 | ~~Plugin name / where source of truth lives?~~ | **RESOLVED** — stays `sdlc-agent-loop`; `claude_plugin/` in this monorepo is source of truth (VD6) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **R2 covers the plugin *and* making `agent-platform` (`agent-cli`) resolvable without a checkout.** The six skills shell out to `agent-cli`; publishing only the manifest leaves the plugin inert. The unit’s own done-condition — “installs **and runs** from its published source on a machine with no local checkout” — cannot be met without the package half. | User | 2026-08-30 |
| VD2 | **The plugin and `agent-platform` release as a locked pair — one git tag fixes both versions.** The skills call specific `agent-cli` subcommands, so a version skew is a broken skill. Enforced by the release process (Task 03), not the installer. Recorded in [ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §3. | User | 2026-08-30 |
| VD3 | **A published plugin requires a hosted-app login.** [ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) allows no anonymous path; the skills already expect `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` (unit P2 / [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md), built). R2 documents PAT setup as a prerequisite and the preflight check verifies it. The only offline tolerance is P2’s existing fail-open spool for a mid-run outage. | User | 2026-08-30 |
| VD4 | **Prerequisites are documented plus a minimal preflight check — no installer framework.** A working install needs a Python env with `uv`, the `codebase-memory-mcp` binary, Claude Code, and a repo onboarded via `agent-cli deploy`. R2 writes these down and adds `agent-cli doctor` (or a `scripts/` equivalent); it does not build a wizard, ship a product Docker image, or vendor `codebase-memory-mcp` (`99-execution-enforcement.md` anti-bloat). | User | 2026-08-30 |
| VD5 | **“Runs from its published source” is verified by a clean-container end-to-end run:** marketplace add → plugin install → `pip install "agent-platform @ git+…@<tag>"` → `agent-cli deploy` on a throwaway public repo → one `change-impact` run → its impact report is produced and the run reaches `GET /api/runs` (or spools per ADR 0044 if the backend is unreachable). The container has only the documented prerequisites and no checkout. | User | 2026-08-30 |
| VD6 | **The plugin stays named `sdlc-agent-loop`; `claude_plugin/` in this monorepo is the source of truth.** The marketplace repo carries the manifest and a pinned release reference produced by the release step, never a hand-maintained copy of skill content. Renaming would break the marketplace identity for any early installer. | User | 2026-08-30 |
| VD8 | **A connected org is granted read access to the platform monorepo so the runtime resolves.** The `git-subdir` marketplace source into `claude_plugin/` and `pip install "agent-platform @ git+…@<tag>"` (package at the monorepo root) both require monorepo read access — ADR 0052 §1's "separate repo / never grants access to platform source" cannot hold with the mechanism ADR 0052 itself chose. Accepted rather than building a build-and-mirror step. Recorded in [ADR 0054](../../../../decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md); the marketplace repo itself stays separate + private. | User | 2026-08-30 |
| VD7 | **`claude plugin validate --strict` conformance is mechanical implementation, not a decision.** `plugin.json` is edited in place: a valid SPDX **proprietary** `license` expression (not an open-source id — Review Note 1), `repository`/`author` in an accepted shape, and whatever fields the installed CLI’s `--strict` requires. The exit code is the acceptance signal. | Derived (repo evidence + spec-synthesizer) | 2026-08-30 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** ([99-execution-enforcement.md](../../../99-execution-enforcement.md)) | No new datastore, queue, service, or framework. Edits to a manifest, seven prerequisite blocks, packaging metadata, and one small preflight helper. Installer/wizard/Docker-image explicitly out of scope (VD4). |
| **No `agent_core` logic change** | `pyproject.toml` metadata and docs only; the skill↔`agent-cli` contract is unchanged and is what the locked-pair release protects (Review Note 7). |
| **[ADR 0031](../../../../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)** | Closes the “plugin needs a private-monorepo checkout” gap it names; distribution is provisioned to the org, not sold standalone. Parity with other coding tools stays satisfied via `agent-cli` (out of scope item 9). |
| **[ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)** | The published plugin still requires a hosted login (VD3); no anonymous path is introduced. |
| **[ADR 0033](../../../../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)** | Honoured — private, org-scoped distribution does not open-source the project ahead of the unmet “one external org” threshold ([ADR 0052](../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §1). |
| **Verification** ([05-verification](../../../coding-tool-prompt.md)) | Done-condition is command-checkable: `claude plugin validate --strict` exit 0, a fresh-venv `pip install` + `agent-cli --help`, and a clean-container end-to-end skill run landing in `GET /api/runs`. |

---

## Success Criteria

- [ ] `uv run pytest` baseline recorded before the first edit and reported again after — unchanged (no Python logic touched)
- [ ] `claude plugin validate --strict claude_plugin/` exits `0` (paste the command and its output)
- [ ] `license` in `plugin.json` is a valid SPDX **proprietary** expression — not `MIT`/`Apache-2.0`/other open-source id
- [ ] `.claude-plugin/marketplace.json` lists `sdlc-agent-loop`; `claude plugin marketplace add <path>` then `claude plugin install sdlc-agent-loop@<marketplace>` both succeed
- [ ] In a fresh virtualenv with **no repo checkout**: `pip install "agent-platform @ git+<url>@<ref>"` then `agent-cli --help` succeeds
- [ ] No `uv pip install -e .` prerequisite line remains in any of the 6 SKILL.md files, `claude_plugin/README.md`, or `cloud_deployment/README.md` — each names the pinned-ref install and the real prerequisites
- [ ] A preflight check reports each missing prerequisite (`codebase-memory-mcp` absent, `AGENT_PLATFORM_PAT` unset, no onboarded repo) distinctly
- [ ] On a clean container with only the documented prerequisites: marketplace add → plugin install → `pip install` from the pinned ref → `agent-cli deploy` on a throwaway public repo → one `change-impact` run produces its impact report
- [ ] That run appears in `GET /api/runs` with `initiated_by` populated — or, if the backend is unreachable, is written to `~/.agent-platform/spool/runs.jsonl` (ADR 0044)
- [ ] The release is one git tag; `plugin.json` `version` and the `agent-platform` version pinned by the SKILL prerequisites match at that tag
- [ ] `docs/status/plugin-packaging.md`’s publish-path section describes the private marketplace + pinned-ref install; no reference to a public GitHub repo or `claude-community` submission remains as the current plan
- [ ] `docs/status/deployment.md` and `docs/status/phase-b-implementation-log.md` have dated entries; `specs/README.md` row 16 and `unit-catalog.md` R2 status updated
