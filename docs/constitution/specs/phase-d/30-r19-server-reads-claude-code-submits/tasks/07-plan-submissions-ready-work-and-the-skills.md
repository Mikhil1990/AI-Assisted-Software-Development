# Task 07 — Plan submissions, ready work, the CLI and the skills

**Spec:** [phase-d/30](../spec-plan.md) · **ADRs:** [0152](../../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §3–§7, [0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §3
**Session:** F. **Depends on:** `tasks/01`, `02`, `03`, `06` recorded verified. **Migration:** none (VD13). **New tests:** none unless asked.

---

## ⚠️ Before you start

- Read ADR 0152 §3–§7 and 0151 §3; VD13, VD14; Review Notes 8 and 10.
- Read `plan_build.py::_run_feature_planning` (`:306–495`) — the packet/approval writes and the
  `planning_question` opening (`~:505–545`); `cmd_level_2`; `supersede_packet`; `POST /api/jobs`
  (`_app.py:3477`); `claude_plugin/skills/feature-planning/SKILL.md` (Output section, `:186–192`) and
  `feature-build/SKILL.md` Step 0.
- **A failed submit exits non-zero; it never spools** (Review Note 8). **The submit never signs.**
- **The plugin never learns or branches on the work kind** (ADR 0107 §4).

## Steps

1. **Server helper** `agent_monitoring/plan_submissions.py::submit_plan(conn, org_id, identity, body)`:
   drafting-persona check (0151 §3: dossier Tech Lead claim → org `tech_lead` slot → admin; `403`
   otherwise); idempotency on `submission_key`; questions → the existing `planning_question` opening
   moved here from `plan_build.py` (moved, not copied); else draft `feature_spec` packet (with
   `context_version`, `submission_key` in its payload) + `feature_spec_build` approval per `tasks/02`
   Step 4; `supersedes_packet_id` → `supersede_packet` + withdraw that packet's pending approval.
2. **Route** `POST /api/runtime/plan-submissions` → `201` new, `200` idempotent repeat, `403`, `404` unknown dossier/handoff.
3. **Hosted path:** `_run_feature_planning`, when running DB-direct on our servers, calls `submit_plan`
   with the system identity rules of 0151 §3 (automatic trigger → no persona check, output assigned to
   the slot). Remove its direct `create_packet`/`supersede_packet`/`create_feature_spec_build_approval` calls.
4. **Native path:** when `AGENT_PLATFORM_PAT` is set and the command is not on the hosted worker,
   `agent-cli plan` / `level-2` (a) pre-flight the drafting check with a no-write
   `POST /api/runtime/plan-submissions?check_only=true` (returns `204` or `403`) **before any LLM call**,
   exiting `1` on `403`; (b) submit via `hosted_client.post_plan_submission`; on any error exit `1`
   with the path of the `task.md` kept on disk. **No `monitoring_db` write on this path.**
5. **Drafting via jobs:** `POST /api/jobs` for `plan` (and `level-2` if added to the allowlist later)
   runs the same drafting check against the caller before creating the job.
6. **Ready work:** `agent_monitoring/plan_submissions.py::ready_work(conn, org_id, identity)` and
   `GET /api/runtime/ready-work` per VD14; `hosted_client.get_ready_work`; `agent-cli ready-work`
   printing JSON.
7. **Skills:** `feature-planning/SKILL.md` — the Output section stops calling the in-chat confirmation
   an approval: after the user confirms the draft, run the submit, report the approval link, and say the
   Tech Lead marks it ready in the app. `feature-build/SKILL.md` — Step 0 starts with
   `agent-cli ready-work`, picks a `ready` item (or shows `sent_back` reasons and offers to revise via
   feature-planning with `--supersedes-packet-id`). Bump the plugin patch version.
8. **Docs:** `map/05` rows (submit, ready-work, jobs check); `map/03` plan flow; `architecture/06`
   Scenario B; `blocks/feature-planning.md`, `blocks/feature-build.md`; `docs/help/` page that describes
   planning from Claude Code, if one exists.

## Evaluation Criteria

1. Scratch script (PAT of the dossier's Tech Lead): submit a plan → `201`, one `draft` `feature_spec`
   packet and one pending `feature_spec_build` approval with `persona == "tech_lead"`; repeat with the
   same `submission_key` → `200`, same ids, row counts unchanged (print counts).
2. Same submit with a PAT of a member who is not Tech Lead or admin → `403`; `?check_only=true` → `403`;
   for the Tech Lead → `204`. Zero rows created by any `check_only` call.
3. A submit with two questions tagged to two personas → two `planning_question` approvals, no packet.
4. Tech Lead approves in the app (cookie) → `ready-work` lists it under `ready`; after a `runs` row with
   that `packet_id`, agent `feature_build`, `status='succeeded'` → it leaves `ready` (Review Note 10).
5. Reject with reason "split into two tasks" → appears under `sent_back` with that reason; a resubmit
   with `supersedes_packet_id` → old packet `superseded`, old approval `withdrawn`, new one pending.
6. Native run with `AGENT_PLATFORM_PAT` set and the API unreachable → `agent-cli plan` exits `1`, prints
   the kept `task.md` path, and `~/.agent-platform/spool/` gains no file (count before = after).
7. Native `agent-cli plan` with a non-owner PAT → exits `1` **before** the LLM client is constructed
   (LLM client factory monkeypatched to raise if called — it is not called).
8. `grep -n "monitoring_db\.\(create_packet\|supersede_packet\|create_feature_spec_build_approval\)" agent_core/cli/plan_build.py` → empty.
9. `claude plugin validate --strict` exits `0`; the two SKILL.md diffs contain no `work_kind`.
10. `uv run pytest` count recorded; updated tests named.
