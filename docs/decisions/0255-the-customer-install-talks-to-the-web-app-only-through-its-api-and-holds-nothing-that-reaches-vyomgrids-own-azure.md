# 0255. The customer install talks to the web app only through its API and holds nothing that reaches VyomGrid's own Azure

**Status:** Accepted — owner ruling 2026-10-04 (code-lane session)
**Date:** 2026-10-04
**Stream:** `deployment`
**Request:** none — small owner-directed fix (the ADR 0209 §1 exception).
**Amends:** [ADR 0228](0228-distribution-is-a-public-marketplace-repo-plus-a-release-attached-wheel.md) §4 (narrows the accepted exposure; it does not remove it).

## Problem

The owner's rule: a customer may use the web app through its HTTP API, but the customer install must not be able to reach
VyomGrid's own Azure. The wheel shipped `agent-cli proddb`, which downloads our production database through our App
Service SCM (Kudu) endpoint, with our app name and resource group as defaults. Nothing checked the built wheel for such
strings. The install text also asked for the `monitoring` extra, which pulls server dependencies a customer does not need.

## Decision

1. **The customer install reaches the web app only through its API.** It uses a PAT scoped to the org
   ([ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md)). The wheel holds no tool, default or identifier
   that reaches VyomGrid's own App Service, SCM endpoint, resource group or App Insights workspace.
2. **`proddb` is an operator script, not a subcommand.** It lives at `scripts/proddb.py` (not in the wheel) and runs as
   `uv run python scripts/proddb.py`. `logdigest` stays in the CLI: it is a published customer command that uses the
   customer's own sign-in and workspace.
3. **The check is mechanical.** `release-pair.yml` unpacks the built wheel and fails on `proddb`, `scm.azurewebsites`,
   `rg-vyomgrid`, `vyomgrid-dashboard` or VyomGrid's App Insights workspace id. The public API address
   `app.vyomgrid.com` is allowed.
4. **The install text asks for no extra.** `agent-cli doctor` skips its server-side packet-wiring check when `fastapi` is
   absent, so a customer install needs no `monitoring` extra.

## What does not change

Access control to the web app stays server-side ([ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §4, [ADR 0191](0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md)).
`agent_core` and `agent_monitoring` source stay readable in the wheel (ADR 0228 §4). The wheel is not split.
