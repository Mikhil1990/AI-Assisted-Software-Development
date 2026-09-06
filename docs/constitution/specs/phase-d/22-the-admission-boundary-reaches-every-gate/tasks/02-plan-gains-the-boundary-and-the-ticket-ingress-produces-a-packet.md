# Task 02 — `agent-cli plan` joins the boundary, and the ticket ingress produces a packet instead of consuming one

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D13 · **Governing ADR:** [0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §2/§3 · **Migration:** none · **Session:** B1 (with `01`)

## ⚠️ Before you start

- **`tasks/01`'s Evaluation Criteria must all be met and verified before this task starts** — this is a
  grouped session and the group rule binds (spec § *Start here*).
- Read ADR 0103 **§3 in full, twice.** It is the one place this spec looks like it is loosening
  ADR 0101 §2 and is not, and the distinction it draws — an ingress *produces*, a consumer *consumes* —
  is what every step below rests on. Read ADR 0101 §1 and §2 alongside it.
- Read the spec's **Review Notes 1, 2, 5, 7 and 8** — five of the twelve are about this task.
- Read, in the source: `agent_core/cli/plan_build.py::cmd_plan` in full, including the `--from-ticket`
  branch at `:85` and the packet creation at `:222`; `agent_core/models/ticket.py` (`Ticket.is_thin`);
  `cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py:84` and
  `cloud_deployment/agent_serverless/adapters/_webhook_queue.py::enqueue_webhook_job`;
  `agent_monitoring/yellow.py` (`CONDITION_SHAPE_REVIEW`, `CONDITION_UNREVIEWED_UPLOAD` and how a
  verdict is read out of `payload_json["shape_review"]["verdict"]`).
- **These are closed and are not forks.** The human path requires `--packet-id` (VD5). The ingress mints
  a packet and proceeds (VD6). The ingress packet is `customer_upload`, never `agent`, and is never
  auto-signed (VD7). `--dossier-id` is optional (VD4). There is no flag that reaches the ingress path.
- **Do not add a shape-review LLM call.** `Ticket.is_thin` is deterministic and already computed. ADR
  0099 §5's bounded pass is a hosted upload-route concern and is out of scope here.
- Record `uv run pytest` before your first edit.

## Steps

1. **`cmd_plan` gains a required `--packet-id`, expecting `feature_intent`, on the human-invoked path**
   — `--request` and `--request-file`. It calls the existing `require_admitted_packet` before any LLM
   client is built and before any run record is started, exactly as `cmd_build` does. Refusal ⇒ ADR 0101
   §4's diagnostic on stderr, exit non-zero, **no run record**.
2. **`cmd_plan` and `cmd_build` gain an optional `--dossier-id`** (VD4). When present:
   - packets these commands write are `subject_type='dossier'`, `subject_id=<that dossier>`;
   - the admission performed is the `--dossier-id` whole-set mode from `tasks/01`, **in addition to**
     the command's own unconditional type.
   When absent, both keep D11's behaviour byte for byte: `subject_type='run'`, single unconditional
   type. **`feature_spec` remains unconditional on `cmd_build` in both cases** (Review Note 5) — routing
   it through the ratified set would stop enforcing it on the no-dossier path and un-fix the bug ADR
   0101 exists for.
3. **The ticket ingress produces.** In `cmd_plan`'s `--from-ticket` branch, after `get_ticket` succeeds
   and before Feature Planning runs, create one `feature_intent` packet:
   - `producer='customer_upload'`, `produced_by=f"{provider}:{ticket.key}"`;
   - `status='draft'` — **nobody signs it here**;
   - `payload_json` carries the ticket's `summary` (and the optional fields the registry declares where
     the ticket has them), plus a `shape_review` verdict of `thin` when `ticket.is_thin` else `usable`,
     tagged with an explicit source field naming it as the deterministic `Ticket.is_thin` signal and
     **not** ADR 0099 §5's LLM pass;
   - subject follows step 2's rule.
   Then **proceed**. The ingress does **not** call `require_admitted_packet` (Review Note 1 — an
   admit-then-catch is a bypass with a `try` around it).
4. **`--packet-id` and `--from-ticket` are mutually exclusive.** `--from-ticket` supplies its own
   produced packet; accepting a consumed one alongside it would be two lookup paths. Usage error, exit
   non-zero, before the ticket fetch.
5. **The ingress cannot be reached without a real ticket.** `--from-ticket` keeps its existing
   requirement of `--ticket-key` and `--ticket-provider ado`, and a `get_ticket` failure still exits
   non-zero with nothing created — the packet is written only after a successful fetch. **No new flag,
   no environment variable and no argument combination other than a successful external fetch reaches
   step 3's branch** (VD6, Review Note 2).
6. **The webhook path keeps working, unchanged.** `ado_boards_webhook.py` and `enqueue_webhook_job` are
   **not edited** — the enqueued `plan --from-ticket …` argv is already exactly what step 3 needs. If
   this task edits the adapter, re-read ADR 0103 §3.
7. **Docs.** `map/05-surface-map.md` — `plan`'s row records `--packet-id` as **BREAKING**, the new
   `--dossier-id`, and the ingress exemption with its two safety properties stated; `build`'s row gains
   `--dossier-id`. `map/03-runtime-flows.md` — the ADO ticket flow gains the packet-production step and
   says the feature reads yellow from that point. `docs/status/plugin-packaging.md` — a dated entry for
   the breaking change and the plugin version bump; `claude_plugin/skills/feature-planning/SKILL.md`
   Step 0 already shells to `admit-packet` and needs the `--dossier-id` mode described. Bump
   `claude_plugin/.claude-plugin/plugin.json` `version`.

## Evaluation Criteria

- **The human path fails closed.** `agent-cli plan --request "add a thing"` with no `--packet-id` exits
  non-zero, prints the four-part diagnostic naming `feature_intent`, and creates **no** run record. Show
  the command, the exit code, and the empty run table.
- **The six refusal modes still hold on the new caller.** Missing, unsigned, wrong type, wrong org,
  wrong addressee and **hosted-app unreachable** each exit non-zero from `cmd_plan`. Show all six exit
  codes. The unreachable case is not optional.
- **The ingress produces and does not consume.** A `plan --from-ticket` run with a stubbed `get_ticket`
  and **no** packet anywhere: exits **0**, and exactly **one** `feature_intent` row exists afterwards
  with `producer='customer_upload'`, `produced_by='ado:<key>'`, `status='draft'`, `signed_by IS NULL`.
  Assert `require_admitted_packet` was **not called** on that path (patch it to raise if invoked).
  **Review Note 1.**
- **The ticket feature reads yellow, and yellow blocks nothing.** After the run above,
  `compute_yellow` for that subject returns `yellow=True`; with a **thin** ticket the reason is
  `shape_review_thin_or_missing`, with a substantial one it is `unsigned`. The plan still produced its
  spec and task file in both cases. `grep -rn "compute_yellow" agent_core/` → **no matches**
  (Review Note 7).
- **No flag reaches the ingress.** `grep -rniE "no.?packet.?check|skip.?packet|skip.?admission|force.?packet|packet.?bypass|--offline" agent_core/ agent_monitoring/ claude_plugin/ cloud_deployment/`
  → **no matches**. `agent-cli plan --from-ticket` without `--ticket-key` still exits non-zero
  (Review Note 2).
- **Mutual exclusion.** `agent-cli plan --from-ticket --ticket-key 1 --ticket-provider ado --packet-id p1`
  exits non-zero as a usage error and performs **no** ticket fetch (stub it to raise).
- **`--dossier-id` changes the subject and nothing else.** The same plan run with and without
  `--dossier-id`: the packet's `subject_type` is `dossier` vs `run`, and with it the dossier's
  required-packets route now lists the packet where it previously did not. Show both rows.
- **The no-dossier build still refuses without `feature_spec`.** `agent-cli build --task-file X` with no
  `--packet-id` and no `--dossier-id` exits non-zero, exactly as D11 shipped. **Review Note 5.**
- **The webhook adapter is untouched.** `git diff --stat cloud_deployment/` shows no change.
- **Still exactly one validation function.** `grep -rn "def require_admitted_packet" agent_core/` → **1**.
- **`claude plugin validate claude_plugin --strict`** → passes, exit 0.
- **`uv run pytest`** at or above the recorded baseline, exit 0. Report both counts.
