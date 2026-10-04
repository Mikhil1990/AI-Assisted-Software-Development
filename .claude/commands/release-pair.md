---
description: Release a matched plugin + CLI pair — tag main and let CI publish to the public marketplace repo
argument-hint: <version, e.g. 0.6.15>
---

# Release pair: $ARGUMENTS

Publishing = pushing the tag `v<version>` (K8). CI (`.github/workflows/release-pair.yml`) then builds the
wheel, syncs the plugin tree into `Mikhil1990/sdlc-agent-loop-marketplace`, and creates the release
there. Follow in order; stop at the first failure.

1. **Clean tree.** `git status --short` and `git branch --show-current`. Not on `main`, or any
   uncommitted change → list them and stop. (Never create a branch — N18.)
2. **Version.** Use `$ARGUMENTS`, else ask. It must equal `version` in `pyproject.toml` and in
   `claude_plugin/.claude-plugin/plugin.json`; if not, say which differs and stop. Also stop if the
   tag `v<version>` already exists locally or on `origin`.
3. **Docs reconciled.** Show the latest entry of `docs/status/phase-b-implementation-log.md` and
   `docs/status/deployment.md` (read the entry index first, then the newest entry) and ask the owner
   to confirm the docs for this version are reconciled. No confirmation → stop.
4. **Publish gate.** Ask once: "Push tag v<version> and let CI publish?" On yes:
   `git tag v<version> && git push origin v<version>`.
5. **Watch.** `gh run list --workflow release-pair.yml --limit 1`, then `gh run watch <id> --exit-status`.
   Green → print `https://github.com/Mikhil1990/sdlc-agent-loop-marketplace/releases/tag/v<version>`.
   Red → name the failing step from `gh run view <id> --log-failed`.
6. **Remind the owner of what is theirs:** the marketplace repo must be **public**, and the first time
   only, the Actions secret `MARKETPLACE_TOKEN` (fine-grained PAT, `contents:write` on the marketplace
   repo only) must exist on this repo. Suggest the clean-machine check:
   `uv tool install "vyomgrid-agent-platform @ <release wheel URL>" && agent-cli --version`.
