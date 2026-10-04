# 0257. `agent-cli doctor` fails when the installed CLI is older than the newest the hosted app knows

**Status:** Accepted — owner ruling 2026-10-04 (code-lane session)
**Date:** 2026-10-04
**Stream:** `deployment`
**Request:** none — small owner-directed change (the ADR 0209 §1 exception).
**Amends:** [ADR 0256](0256-the-distribution-is-named-vyomgrid-agent-platform-and-a-latest-release-carries-the-newest-wheel.md) (adds the update path; does not change the channel).

## Problem

A test machine kept CLI 0.7.1 and plugin 0.7.1 after 0.7.2 shipped. `doctor` printed all `[OK]`. Nothing told the user to
update. The owner's rule: nothing is done by hand on a machine — it runs through the in-app help page (copy a line) or the plugin.

## Decision

1. **`GET /healthz` also returns `cli_version`** — the `agent_core.__version__` of the deployment. The route stays public and
   keeps its `status: ok`. The deployment ships from the same tag as the wheel, so this is the newest CLI it knows.
2. **`doctor` adds one check, "agent-cli is the newest version".** It compares the installed version with `cli_version`.
   Older → `[FAIL]` and a message that names the README update lines and the plugin update. Same or newer → `[OK]` (the app may
   lag the release). **No line** when the app is unreachable, is an older deployment without the field, or the CLI runs from a
   checkout (`unknown`).
3. **The three skills tell the user** to run the update lines and update the plugin too, then stop, when `doctor` says the CLI is
   behind. The help page (Q1, Q3) and the plugin README carry the two update lines, so a user copies them.

## Consequences

- The check only sees the CLI. The plugin version is visible only inside Claude Code; the message and the skill text name both updates.
- The newest version is the deployed app's, not the GitHub `latest` release. If the app is deployed before the release finishes, a
  client may be told to update to a wheel that is not up yet. Deploy after the release.
- The pinned install line stays in the SKILL.md files ([ADR 0256](0256-the-distribution-is-named-vyomgrid-agent-platform-and-a-latest-release-carries-the-newest-wheel.md) §3).
