# 0256. The distribution is named `vyomgrid-agent-platform` and a `latest` release carries the newest wheel

**Status:** Accepted — owner ruling 2026-10-04 (code-lane session)
**Date:** 2026-10-04
**Stream:** `deployment`
**Request:** none — small owner-directed change (the ADR 0209 §1 exception).
**Amends:** [ADR 0228](0228-distribution-is-a-public-marketplace-repo-plus-a-release-attached-wheel.md) (the install line only; 0228 is not edited).

## Problem

Every install line names one version. The owner wants a client to take the newest release without naming a version, and the
pinned link must keep working. A plain `releases/latest/download/<file>.whl` link cannot work: a wheel's file name carries
its version. `uv --find-links <release asset page>` does work (checked 2026-10-04 against the real v0.7.1 release: it
resolved `agent-platform==0.7.1`). But `--find-links` also reads PyPI for the same name, and PyPI already holds an
unrelated `agent-platform` (0.1.0). A higher version published there would win. This is dependency confusion. The pinned
direct-URL install is not exposed to it.

## Decision

1. **The distribution is named `vyomgrid-agent-platform`.** Wheel file: `vyomgrid_agent_platform-<VER>-py3-none-any.whl`.
   Import packages (`agent_core`, `agent_monitoring`, `agent_human`) and the command `agent-cli` do not change.
2. **A second release, tag `latest`, sits in the marketplace repo.** `release-pair.yml` force-moves the `latest` tag to the
   release commit and keeps only the newest wheel on it. `v<VER>` stays the GitHub "Latest" release. The latest install line is
   `uv tool install --upgrade vyomgrid-agent-platform --find-links https://github.com/Mikhil1990/sdlc-agent-loop-marketplace/releases/expanded_assets/latest`.
3. **The SKILL.md prerequisites keep the pinned line only** (owner Q3 = A). The plugin text calls flags of its own version, so
   plugin and CLI stay a locked pair. The plugin README shows both lines.
4. **Existing clients migrate once.** `uv tool uninstall agent-platform`, then either install line. Checked on this machine:
   a plain install of the new name fails with "Executable already exists: agent-cli"; `--force` works but leaves a stale
   `agent-platform` entry in `uv tool list`. Uninstall first is the clean path. `agent-cli doctor` gets no check for the old
   name (skipped: it would only run after the old tool is already gone or shadowed).

## What does not change

`~/.agent-platform/` (spool and config), the cookies `agent_platform_session` / `agent_platform_csrf`, the browser events
`agent-platform:*`, `.git/agent-platform.lock`, thread names, the Vault path `secret/data/agent-platform`, the ticket marker,
the VS Code extension id, and the manifest key `agent_platform_ref`. Renaming any of these would orphan data or sign users out.

**The webhook bundle keeps the old name.** `cloud_deployment/webhook-bundle.json` pins `agent-platform @ git+…@v0.6.1`. At that
ref `pyproject.toml` still says `agent-platform`; pip refuses a requirement whose name differs from the project name. Move
that line only when the ref moves past the rename. `cloud_deployment/pyproject.toml` (`agent-platform-cloud`) is a separate
distribution and is not shipped to clients.

## Residual risk (owner Q1 = A)

A rename helps only while no one else owns `vyomgrid-agent-platform` on PyPI. It was free on 2026-10-04 (as were `vyomgrid` and
`vyomgrid-agent-cli`). The durable fix is that VyomGrid registers the name itself — an empty placeholder release, done by the
owner, never by a session (K8). Until that is done, the `latest` install line carries the same exposure the old name had.
