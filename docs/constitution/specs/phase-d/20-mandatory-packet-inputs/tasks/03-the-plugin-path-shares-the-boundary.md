# Task 03 — the plugin path reaches the same check, and cannot bypass it

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D11 · **Governing ADR:** [0101](../../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) §3 · **Migration:** none

## ⚠️ Before you start

- **Session B1 (`tasks/01`+`02`) must be done first**, with every criterion of both verified.
- Read ADR 0101 **§3** and
  [ADR 0031](../../../../../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
  — nothing may be reachable through one vendor's plugin only, and equally, nothing may *escape* a
  boundary by going through one.
- Read the spec's **Review Notes 4 and 5**.
- Read `claude_plugin/skills/*/SKILL.md` for the four native skills, and
  `docs/status/plugin-packaging.md`.
- **"Two execution models under one agent name" is an existing problem in this codebase. This task must
  not deepen it** — the check is one implementation reached from both doors, never a second copy.
- Record `uv run pytest` before your first edit.

## Steps

1. **Locate the convergence point** — where `agent-cli` and the plugin's native skills both reach the
   agent. If they do not currently converge, make them converge *there*, and say so explicitly in the
   log: that is a seam change and it is the reason this task is its own session.
2. **Thread the packet id through the native-skill path.** Each of the four `SKILL.md` files that
   invokes a gated agent asks for and passes the packet id, and the skill's own documentation says what
   to do when there isn't one — the same three routes as the CLI refusal.
3. **The plugin path refuses identically.** Same typed error, same diagnostic content, same non-zero
   result surfaced to the user. A customer must not be able to tell which door produced the refusal,
   except by the surface it is rendered in.
4. **Bump the plugin version** and validate the manifest.
5. **Docs.** `docs/status/plugin-packaging.md` gains a dated entry recording the breaking change to the
   skills' inputs; `map/06-public-surfaces.md` records the plugin-side surface;
   `map/02-module-graph.md` records the convergence if step 1 moved it.

## Evaluation Criteria

- Invoking a gated agent through the plugin path with no packet refuses, with the **same** four-part
  diagnostic the CLI produces. Show both outputs side by side and show they carry the same fields.
- **Still exactly one validation function**, now with call sites from both paths. Show the `grep`: one
  definition, and both entry points reaching it. A plugin-side copy fails this criterion.
- There is no plugin-side configuration, skill argument or environment variable that skips the check.
  `grep` `claude_plugin/` for a skip, force or offline flag and show none exists.
- `claude plugin validate --strict` passes. Show the command and its output.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Anything in unit **D10** or **D12**. Changing how the native skills report runs
([ADR 0044](../../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s
spool stays fail-open and is not touched here).

## Close the loop

Session **B2** is this task alone — one dated entry in
`docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it, with
Steps, criteria and real signals, pytest before/after, files touched, and `plugin-packaging.md` /
`map/02` / `map/06` reconciled. **This is the last task of unit D11** — flip the spec-plan's
`**Status:**` line to `built` with the date and verified pytest count, and state plainly any criterion
across the three task files that could not be verified and why.
