# 0098. Repo-profile staleness is an invocation-failure signal riding existing runs; growth is a note, not a finding

**Status:** Accepted — **built** (unit D9, 2026-09-06 — `classify_invocation` wired into the sandbox test run)
**Date:** 2026-09-05
**Builds on:** [ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
(the profile is versioned, not signed — this is the freshness signal that makes a signature redundant).
**Applies without amending:** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the check runs in the execution runtime, never hosted),
[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) (its
"nothing here may run a periodic poller" is the governing spirit, extended by analogy beyond
observability), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(staleness is surfaced, never enforced or auto-resolved).
**Scopes:** unit **D9**; spec [phase-d/18](../constitution/specs/phase-d/18-repo-profile/spec-plan.md).

## Context

The repo profile is not signed, so it has no `ratified_against_version` to go stale against. Its
freshness signal is executable instead: **the profile is stale if and only if a command it names no
longer runs.** Two mechanics were left open — how to tell "this command is broken" from "the tests
fail", and what the anti-growth check does when the file outgrows its template.

The second question matters because the headline risk is not staleness. **It is that the profile
becomes where customers put everything** — it is the one document they can change without an approval
in the way, and every convention pushes it to grow: industry templates recommend six to nine sections,
the human average measured in AGENTbench was 641 words across 9.7 sections, and the loudest published
critique of `AGENTS.md` is that it holds too *little* product context. Grown, it becomes a repo-local
copy of the brain that drifts, is trusted, and contradicts the hosted truth silently.

## Decision

### 1. The check rides existing runs. There is no scheduler.

Code Correction and Feature Build **already execute** the profile's test command in the execution
runtime. The check is one exit-code classification on a command those runs already issue, so a command
that no longer exists is detected at **zero extra compute**. Nothing here polls, nothing is scheduled,
and no run is made solely to check the profile. Executing a customer's test command on a timer would
be a cost, a sandbox and a permission question all at once, and none of them need answering.

### 2. Invocation failure means the profile is wrong; a test failure never does

The classification is deterministic and reads the exit code and the first line of `stderr` of the
process the runtime already spawned:

| Signal | Meaning | Action |
|---|---|---|
| Exit **127** (command not found), **126** (found, not executable) | The command named in the profile does not exist in this tree | **Profile stale** |
| The shell could not resolve the invocation at all — no such file or directory for the interpreter, missing script path, missing runner binary | Same | **Profile stale** |
| A named precondition is absent in a way the runner reports before running anything (e.g. the test runner exits with its own usage/collection error, not a test result) | The profile's preconditions no longer describe this tree | **Profile stale** |
| The named tool ran and reported failing tests — **any** exit code it produces from an actual test run | The tests fail | **Ordinary run result. Never a staleness signal.** |

**The distinction is "did the named program run", not "did it succeed".** A test suite that fails is
the product working; a command that cannot be invoked is the document lying. Where a runner's exit
codes are ambiguous, the classification **defaults to "the tests fail"** — a false staleness signal
teaches people to ignore the signal, and that is the more expensive error.

### 3. A stale profile surfaces; it is never auto-corrected

The run records which command failed to invoke and says so in its output, and the hosted profile is
flagged. **Nothing rewrites the profile automatically** —
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) governs, and the
correction is the customer's thirty-second edit that
[ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
§5 exists to make cheap.

### 4. The anti-growth check is a **note**, not an approvals-queue finding

At mirror time, the profile is checked against its template:

- **Length tripwire: more than 150 lines.** Chosen as roughly twice the ~80-line template and well
  under the 641-word / 9.7-section human average the evidence measured — high enough that ordinary
  authoring never trips it, low enough to catch a product description being pasted in. It is a
  **tripwire, not a cap**: nothing truncates, nothing rejects.
- **Heading tripwire: any heading outside the five-section template**, matched by normalised heading
  text.

A violation attaches a **note to the run** naming which tripwire fired and saying, in one line, that a
product description belongs in the brain. **It does not open an `approvals` row.** An approvals-queue
finding would be a third mandatory human touchpoint against
[ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)'s cap of
two, and it would function as a soft gate on a document
[ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
§5 deliberately left ungated.

**This narrows the 2026-09-05 brainstorm**, which recommended "raises a finding". Recorded here rather
than absorbed silently, because it is a real weakening of the only mitigation available for the
headline risk. The honest statement of the residual: if a customer ignores the note, the profile grows
and the platform has no further lever — that is the price of §5, and §5 is the decision that buys the
only measured positive effect.

### 5. The contradiction nudge shares the same restraint

[ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
§7's nudge — their file names a command ours knows to be wrong — fires **only on that**, never on
"ours has more detail", and lands as a run note on the same path as §4. One notice per contradiction
per profile version, not once per run.

## Rejected alternatives

- **A scheduled freshness job.** Rejected — it invents a poller
  ([ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s spirit),
  and it executes customer commands on our trigger rather than theirs.
- **Run the commands hosted.** Rejected outright by
  [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md).
- **Treat any non-zero exit as staleness.** Rejected — it marks the profile stale every time a test
  legitimately fails, which is most of the time a Code Correction run is worth making, and the signal
  becomes noise within a week.
- **Auto-repair the command from the index.** Rejected — the index cannot rank build entry points
  (that is the reason the profile exists), and it would silently rewrite a document the customer owns.
- **Make the growth check a finding, or hard-cap the length.** Rejected per §4 — third touchpoint, and
  a gate on a deliberately ungated document.
- **No growth check at all.** Rejected — the growth risk is the headline risk, and a note is the
  cheapest instrument that still names it.

## Consequences

- The runtime must **capture the exit code and first `stderr` line** of the profile's commands, which
  the run path already spawns; no new execution is introduced.
- Two note kinds reach run output: `profile_command_uninvokable` and `profile_template_drift`. Neither
  creates an `approvals` row, and neither blocks a run.
- **The freshness signal is only as good as the commands being run**, so a profile whose lint or
  typecheck command no run ever issues is never checked. Recorded as an accepted limit rather than
  fixed with a scheduled run.
- `agent_monitoring/staleness.py` is **not** touched — it computes section staleness for signed
  baseline objects, and the profile is neither signed nor a section.
