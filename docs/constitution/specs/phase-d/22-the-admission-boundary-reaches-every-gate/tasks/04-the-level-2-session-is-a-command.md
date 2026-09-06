# Task 04 — the level-2 session becomes a command, admits its hand-off per repo, and produces that repo's spec

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D13 · **Governing ADR:** [0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §5 · **Migration:** none · **Session:** B2 (with `03`)

## ⚠️ Before you start

- **`tasks/03` must be built and its Evaluation Criteria verified** — the per-repo `feature_spec` this
  task produces is admitted by the path `03` finished.
- Read ADR 0103 **§5**. Read [ADR 0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §3 (the per-repo hand-off, and its **write-once** rule) and ADR 0099 §3's fold of `dossier_handoffs`
  into `packets`. Read [ADR 0031](../../../../../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
  — this is the reason level-2 is a command and not only a skill.
- Read the spec's **Review Notes 6 and 12.**
- Read, in the source: `agent_monitoring/api/_helpers.py::_approve_level_1_decision` (the loop over
  `dispatch["repos"]` that cuts the packets, `:2461`); `agent_monitoring/level_1.py::build_repo_handoff`
  and the `slice` / `seam_contracts` keys it emits; `agent_monitoring/db_sqlite.py:3295` (the write-once
  refusal); `agent_core/packet_admission.py::require_admitted_packet`'s `repo_connection_id` parameter;
  `agent_core/orchestrator.py::enqueue_job`; `agent_core/cli/_main.py` (how a subcommand is wired).
- **These are closed and are not forks.** Level-2 is its **own command**, not an overload of
  `agent-cli plan` and not a skill-only path (VD10). It admits `repo_handoff` **keyed on
  `repo_connection_id`**. It **produces** that repo's `feature_spec`. `repo_handoff` stays write-once —
  a re-run admits the same packet and never cuts a new one (Review Note 12).
- Record `uv run pytest` before your first edit.

## Steps

1. **`agent-cli level-2 --handoff-packet-id <id> --repo-path <…>`.** A new subcommand. Before anything
   else it calls the existing `require_admitted_packet` with `expected_type='repo_handoff'` and the
   `repo_connection_id` this invocation is for, so a multi-repo feature admits **that repo's** packet
   and refuses another repo's. Refusal ⇒ ADR 0101 §4's diagnostic, exit non-zero, no run record.
2. **It plans against the hand-off.** The admitted packet's `slice` and `seam_contracts` are the scope
   the planning pass is given — not the whole feature description. Reuse `cmd_plan`'s planning flow
   rather than duplicating it; if that requires extracting a shared helper, extract it (no new agent, no
   new LLM path).
3. **It produces that repo's `feature_spec`.** One packet, `producer='agent'`,
   `produced_by='feature_planning'`, `status='draft'`, `subject_type='dossier'` with the hand-off's
   dossier, and `repo_connection_ids` set to **that repo's connection**, so the per-repo build admits it
   through `tasks/03`'s unchanged path. It opens the same `feature_spec_build` gate `cmd_plan` opens, so
   a human signature admits it — no new signing path.
4. **Level-1 approval enqueues one level-2 job per repo.** In `_approve_level_1_decision`'s existing
   loop, after each `repo_handoff` packet is created, enqueue one `level-2` job carrying that packet's
   id. The id never travels by convention (VD10). A repo that was **skipped** because a hand-off already
   existed enqueues nothing new — re-approving a level-1 gate must not re-dispatch level-2 sessions.
5. **Write-once is untouched.** This task does not edit `create_packet`'s `repo_handoff` branch. A
   level-2 re-run with the same `--handoff-packet-id` admits the same packet and succeeds; it cuts no
   second hand-off (Review Note 12).
6. **The plugin reaches the same command.** `claude_plugin/skills/feature-planning/SKILL.md` documents
   the level-2 invocation as shelling to `agent-cli level-2` — the same door, never a parallel path
   (ADR 0031, ADR 0101 §3). Bump `claude_plugin/.claude-plugin/plugin.json` `version`.
7. **Docs.** `map/05-surface-map.md` — the new `level-2` command row. `map/03-runtime-flows.md` — the
   level-1 → per-repo level-2 → per-repo build flow, end to end. `map/02-module-graph.md` — the new CLI
   module edge and the `_helpers` → `enqueue_job` fan-out. `docs/status/plugin-packaging.md` — a dated
   entry.

## Evaluation Criteria

- **The command exists and fails closed.** `agent-cli level-2 --handoff-packet-id nope --repo-path .`
  exits non-zero with the four-part diagnostic naming `repo_handoff`. With
  `AGENT_PLATFORM_API_URL` unset it exits non-zero with the `unreachable` reason.
- **It is keyed on the repo connection.** Seed one dossier with **two** repo connections and therefore
  two `repo_handoff` packets. Invoking level-2 for repo A with repo **B's** packet id exits non-zero
  with the `wrong_addressee` reason; with A's own id it exits 0. Show both exit codes and both reasons.
- **It produces the right per-repo spec.** After a passing level-2 for repo A, exactly one
  `feature_spec` packet exists whose `repo_connection_ids` is `[A]`, `status='draft'`, and exactly one
  `feature_spec_build` approval was opened. Show the rows.
- **The per-repo build admits it unchanged.** Sign that packet and run `agent-cli build --packet-id <it>
  --dossier-id <the dossier>`: exit 0, through `tasks/03`'s code with no new branch. `git diff` shows no
  change to `require_admitted_packet` or to `cmd_build`'s admission logic in this task.
- **Level-1 approval fans out once per repo.** Approving a level-1 gate naming two repos enqueues
  exactly **two** `level-2` jobs, each carrying a distinct, correct packet id. Show the jobs table.
- **Re-approval does not re-dispatch.** Re-resolving the same level-1 gate creates **zero** additional
  `repo_handoff` packets and **zero** additional `level-2` jobs. Show both counts before and after.
- **Write-once holds.** A second `create_packet` for the same `(dossier, connection)` still raises
  `ValueError`. `git diff agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py` shows no change
  to that branch. **Review Note 12.**
- **Still exactly one validation function.** `grep -rn "def require_admitted_packet" agent_core/` → **1**.
  `grep -rn "level_2\|level-2" claude_plugin/` shows the skill shelling to the command, and no
  reimplementation.
- **`claude plugin validate claude_plugin --strict`** → passes, exit 0.
- **`uv run pytest`** at or above the recorded baseline, exit 0. Report both counts.
