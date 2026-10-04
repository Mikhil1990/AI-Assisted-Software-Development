# Task 02 — `admit-packet` writes the local work file: spec, evidence page, task file, Mode A results

**Spec:** [phase-b/93](../spec-plan.md) · VD5, VD6 · session A · no migration · CLI only

## ⚠️ Before you start

- `tasks/01` must be logged done with every criterion verified.
- Read the spec's VD5, VD6 and Review Note 5. Read `agent_core/cli/native.py:239-354` (`cmd_admit_packet`,
  `_admit_ratified_set`) before editing.
- Admission must keep failing closed (ADR 0101). The work file is written only after a successful admission.
- No new test (K7). No commit (K8).

## Steps

1. `agent_core/hosted_client.py`: add `get_approval(approval_id)` calling `GET /api/approvals/{id}`, shaped like
   `get_packet` (`:492-533`).
2. `agent_core/cli/_main.py` (`:829-862`): add `--approval-id` and `--print` to `admit-packet`.
3. `agent_core/cli/native.py::cmd_admit_packet`: after a successful admission, write
   `.sdlc-agent/work/<packet_id>.md` under the repo root with VD5's four headings. If the file exists, leave it
   unchanged and print "kept". Render the evidence items as `- **E3** — "<quote>" — <source ref> — not checked against code — <why>`,
   or VD6's line. `--print` prints the path.
4. Reconcile the `docs_sync` sections: map/05 (CLI surface row for `admit-packet`).
5. Append the implementation-log entry.

## Evaluation Criteria

1. **Written.** With a stubbed hosted client returning a `feature_spec` packet (2 evidence items) and an approval
   with `task_file_content`, `agent-cli admit-packet --packet-id P --expected-type feature_spec --approval-id A --print`
   exits 0, prints the path, and the file has exactly the 4 headings in order. Paste `grep -n "^## " <file>`.
2. **Kept (Review Note 5).** Append a line under `## Mode A results`, run the same command again: the line is still
   there and the command prints "kept".
3. **Fail closed.** A refused packet exits non-zero and no file is created (`ls .sdlc-agent/work/` shows nothing new).
4. **No evidence (VD6).** A packet with no `evidence` key, and one with `status: "failed"`, each produce
   "No claims to check for this request" plus the reason under `## Evidence page`.
5. **Old call unchanged.** Without `--approval-id`, admission output is the same "admitted … version N" line as
   before, plus the path line; the task-file heading says "not fetched".
6. `uv run python -m py_compile agent_core/cli/native.py agent_core/cli/_main.py agent_core/hosted_client.py` exits 0.
7. Targeted existing tests, end of session: run `grep -rl "admit_packet\|admit-packet\|hosted_client" tests` and
   then `uv run pytest <those files> -q`. All pass; record the line.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md`.
- map/05 updated.
