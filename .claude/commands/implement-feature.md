---
description: Implement an approved VyomGrid feature end-to-end — spec to PR-ready, all from this window
argument-hint: <feature-request-id-or-URL>
---

# Implement approved feature: $ARGUMENTS

This feature request is **already approved** (stakeholders + tech lead) and has an
**approved specification** in the VyomGrid web app. Your job: take it from spec to a
PR-ready change — and do EVERYTHING from your own terminal in this window. Never hand a
command back to me to run that you can run yourself. The only things that stop for me
are: a decision the spec left open, my plan approval, my look at the working feature,
and my go-ahead to open the PR.

## Phase 0 — Environment self-check (fix it yourself, don't delegate to me)

1. Verify, in order, and fix what's broken without asking me:
   - `agent-cli doctor --repo-path .` — if it reports anything missing, fix it in this
     window (install, rebuild the map with `agent-cli onboard-repo --repo-path .`, etc.).
   - `AGENT_PLATFORM_PAT` set but unverifiable → say so and stop; a broken credential is
     mine to fix, never yours to guess around.
2. Do not proceed until doctor is fully green.

## Phase 1 — Get the spec

1. If $ARGUMENTS is empty or a bare "ready"/"next": run `agent-cli ready-work` yourself,
   show me the `ready` list, and ask me which one to build. If exactly one is ready,
   confirm it and proceed.
2. Otherwise resolve **$ARGUMENTS** (an ID or a web-app URL — either works) to its
   feature request and spec.
3. Fetch the approved spec (via the API with the PAT — `curl` it yourself; only if no
   fetch path works, ask me to paste it).
4. Print a short summary: what the feature is, the done-scenario in the owner's words,
   and every decision the spec has already closed.
5. If the spec has open questions, TBDs, or contradictions — STOP and ask me. Never
   silently pick an answer for a decision the spec left open. A closed decision is not a
   choice: if the spec named a rejected alternative, use the accepted one even if the
   other looks cheaper.

## Phase 2 — Plan (wait for my OK)

1. Break the spec into an ordered list of small, independently verifiable steps.
2. Show me the plan and WAIT for my confirmation before writing any code.
3. If the work plainly exceeds one session, propose the split (what now, what later)
   instead of starting and hoping.

## Phase 3 — Implement

1. Record the test baseline BEFORE your first edit: run the project's test suite and
   note the count. If it differs from what the spec expects, tell me now, not later.
2. Implement one planned step at a time — small, testable segments, never one dump.
3. After each step, verify it yourself with real signals: run the tests, the linter,
   the build — show me the actual command output. Never self-report a step as done.
4. Respect existing conventions and architecture. A structural seam change (new module
   boundary, new integration point) is a decision — stop and raise it to me first.
5. Touch nothing unrelated to the spec: no reformatting, no drive-by "improvements".
6. Do not commit, push, or open a PR yet.

## Phase 4 — Verify and show me

1. Run the full test suite; report before/after counts honestly.
2. Run the linters/builds this project uses — real output, not claims.
3. Walk me through the spec's done-scenario working in the actual code — what a person
   would now see or do.
4. List anything you could NOT verify and why. Honesty here is mandatory.
5. WAIT for my go-ahead.

## Phase 5 — Submit (still from this window)

1. On my go-ahead: check the repo's branch/PR convention; if it isn't obvious, ask me
   once. Then commit and open the PR yourself with a summary mapping each spec point
   to what was done.
2. Report the run back to the platform so it shows in the web app:
   ```bash
   agent-cli report-run --help   # then report with the feature/request id
   ```
   If the reporting command doesn't exist in this version, say so plainly — never fake it.
3. End with a hand-off: what was done, what was verified and by what signal, what
   remains, and exactly where the next session picks up.
