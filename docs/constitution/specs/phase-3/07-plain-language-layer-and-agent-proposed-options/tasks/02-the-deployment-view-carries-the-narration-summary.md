# Task 02 — The `deployment_view` carries the narration summary it already produces

**Spec:** [The plain-language layer and agent-proposed options](../spec-plan.md) · unit **A7** · session **A** (with `01`)
**Migration:** none. No new route, no new LLM call, and **no prompt change** in this task.

## ⚠️ Before you start

- Read [ADR 0114](../../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
  §1, §2; the spec's **VD2, VD4, VD5, VD7** and **Review Notes 4, 5, 10**; and
  [ADR 0061](../../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
  §5 (Infrastructure is read-only by construction — nothing here changes that).
- **Verify `01`'s Evaluation Criteria are all met before starting this task.** Use the same field
  name (`plain_summary`) and the same omit-when-empty convention it settled.
- **Read first:** `agent_core/cli/infra.py::_cmd_infra_audit_inventory` — the narration call and its
  two degrade paths (line ~93–101), and the `deployment_view_payload` block (line ~138–166);
  `agent_core/agents/infrastructure.py`'s `DEFAULT_SYSTEM_PROMPT` (line ~22) for the **required
  section headings** it already emits (`## Summary`, `## Inventory`, `## Drift`, `## Answer`);
  `agent_monitoring/packet_types.py`'s `deployment_view` entry (line ~144).
- **The prose already exists.** `context.audit_narrative` is produced, stored on
  `audit_reports.narrative`, and then ignored by the packet. This task attaches part of it. **You are
  not writing a summarizer and you are not editing the Infrastructure prompt** (VD2) — if you find
  yourself doing either, stop.

## Steps

1. **Add a small deterministic helper that extracts the `## Summary` section body** from a narration
   — the text between that heading and the next `##` heading, stripped. Not the whole report: the
   inventory and drift lists are the detail the packet already carries structurally, and repeating
   them as prose is what makes a summary worthless.
2. **Attach it to `deployment_view_payload` as `plain_summary`, only when non-empty.** Absent
   narration (no credentials, or a failed call — both already logged at `infra.py:99`/`:101`) and a
   narration with no recognisable `## Summary` heading both result in **no key at all** (VD7 — task
   `04` renders the absence). The audit report, the run record and the packet are all still written
   exactly as today.
3. **`PACKET_TYPES["deployment_view"].optional_fields` gains `"plain_summary"`** (Review Note 10).
   `required_fields` unchanged; the six types unchanged; `verify_packet_wiring()` not edited.
4. **Nothing else in the command changes** — not the inventory, not the drift payload, not
   `_recycle_action`/`_recycle_argv`, not the dry-run output, not the `report-baseline` path below it.

## Evaluation Criteria

1. **The happy path attaches the summary, and only the summary.** Run `agent-cli infra-audit` against
   a stub LLM client returning a narration with all four required headings. Paste the packet's
   `payload_json`: `plain_summary` equals the `## Summary` body **verbatim**, and contains none of the
   `## Inventory`, `## Drift` or `## Answer` text.
2. **No credentials ⇒ no key, and nothing else changes** (Review Note 5). Same run with credentials
   unset. Paste: the packet's `payload_json` (**no** `plain_summary` key; `resources` present as
   today), the `audit_reports` row still created with `narrative` NULL, and the command's exit code
   ⇒ **0**.
3. **A failed narration behaves the same as no credentials.** Stub the client to raise. Paste the same
   three signals plus the existing warning line, and confirm the exit code is still **0**.
4. **A narration without a `## Summary` heading yields no key** — not the whole report, not an empty
   string. Paste `payload_json`.
5. **A recycled `deployment_view` carries it** (Review Note 4). Recycle the packet from criterion 1
   and paste the superseding packet's `payload_json` with `plain_summary` present and `supersedes`
   set.
6. **The Infrastructure agent is untouched** (VD2). Paste `git diff --stat -- agent_core/agents/infrastructure.py`
   ⇒ empty.
7. **The registry change is additive only.** Paste `git diff -- agent_monitoring/packet_types.py` for
   this task (one `optional_fields` tuple), then
   `python -c "from agent_monitoring.packet_types import verify_packet_wiring as v; print(len(v()))"`
   ⇒ **6**.
8. **Read-only posture is intact.** `uv run pytest tests/agent_core/test_cloud_query_readonly.py` ⇒
   passing; paste the result.
9. **Nothing structural was added.** `git status --porcelain alembic/versions/` ⇒ empty; the diff adds
   no route and no `build_llm_client` call (paste
   `git diff -- agent_core/cli/infra.py | grep -c 'build_llm_client'` ⇒ **0**).
10. **Test suite.** `uv run pytest` — real count against session A's baseline. No new tests (K7).
