# 0228. Distribution is a public marketplace repo plus a release-attached wheel

**Status:** Accepted — owner ruling 2026-09-29 (code-lane session).
**Date:** 2026-09-29
**Amends:** [ADR 0052](0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §1–§2 (the vehicle);
[ADR 0054](0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md) (no org needs monorepo read access to install).

## Context

Nothing was installable by a customer: the CLI came from a `git+https` URL of this private repo, and the
marketplace entry pointed the plugin (`git-subdir`) at the same private repo. Unauthenticated `git ls-remote`
against both repos fails.

## Decision

1. **Vehicle.** The `Mikhil1990/sdlc-agent-loop-marketplace` repo is **public**. Its git tree holds only the
   plugin (`plugins/sdlc-agent-loop/`, copied from `claude_plugin/`), `marketplace.json` (relative `source`)
   and a README. The CLI is a **wheel attached to a GitHub Release on that repo**:
   `uv tool install "agent-platform @ https://github.com/Mikhil1990/sdlc-agent-loop-marketplace/releases/download/v<X.Y.Z>/agent_platform-<X.Y.Z>-py3-none-any.whl"`.
2. **Matched pair unchanged.** One tag `v<X.Y.Z>` = plugin state + wheel, same version. CI
   (`.github/workflows/release-pair.yml`) refuses a tag that differs from `pyproject.toml` or `plugin.json`.
3. **CI syncs the plugin tree on every tag** (not a fixed tree with a `releases/latest/download/` link): a
   wheel's filename carries its version and `uv` requires a valid wheel filename, so no stable "latest" URL
   exists. The workflow copies `claude_plugin/`, substitutes `{{VERSION}}` in the install text, commits to the
   marketplace `main`, and creates the release with `--target` that commit. Token: Actions secret
   `MARKETPLACE_TOKEN` (fine-grained PAT, `contents:write`, marketplace repo only).
4. **This repo stays private.** Docs, specs, ADRs and history never cross; only the plugin tree and the wheel do.
   **Accepted exposure:** a wheel is a zip of readable Python — the `agent_core` / `agent_monitoring` source
   ships in it. Compiled or obfuscated wheels are not decided here.
5. The publish act is the tag push (K8), driven by `/release-pair`.

## Consequences

- `agent-cli --version` now exists (reads installed metadata) so an install can be proven.
- Not decided, follow-ups: `agent-cli package-webhook` still writes a `requirements.txt` with the private git
  ref; older marketplace commits still name the private repo and SHAs (harmless); plugin `plugin.json`
  `repository` and README `../docs/…` links point at the private repo and will 404 publicly.
