# Task 01 — The `feature_spec` carries a plain summary and its rejected alternatives

**Spec:** [The plain-language layer and agent-proposed options](../spec-plan.md) · unit **A7** · session **A** (with `02`)
**Migration:** none. There is no migration anywhere in this spec. If you reach for `alembic revision`,
a new route or a second LLM call, stop and report it.

## ⚠️ Before you start

- Read [ADR 0114](../../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
  §1, §2, §4, §6 **in full**; [ADR 0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §1/§3; [ADR 0106](../../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)
  §4; and the spec's **VD1, VD4, VD5, VD10, VD12** and **Review Notes 1, 3, 4, 6, 10**.
- **Settle first — this task edits an LLM prompt and a packet-writing path in one sitting.** Do them
  as two checkpoints: steps 1–3 are the agent, steps 4–7 are the artifacts. Verify Checkpoint A's
  criteria in full before starting Checkpoint B.
- **Read these before touching the agent:** `agent_core/agents/feature_planning.py` — `SHARED_RULES`
  (line ~23), `DEFAULT_SYSTEM_PROMPT` and its Format A / Format B block (line ~43), `SPEC_RE` /
  `TASK_RE` / `CLARIFY_RE` (line ~87) and `_parse_plan_output` (line ~99); and
  `agent_core/context/context_bus.py::FeaturePlanResult` (line ~111).
- **Read these before touching the artifacts:** `agent_core/cli/plan_build.py` —
  `spec_approval_summary` (line 116), `_run_feature_planning` (line ~295) and the
  `feature_spec_payload` / `FeatureSpecBuildApproval` block inside it (line ~420–460); and
  `agent_monitoring/packet_types.py`'s `feature_spec` entry (line ~86).
- **`_run_feature_planning` is the single producer**, shared by `cmd_plan` (line 288) and
  `cmd_level_2` (line 653), and it is also what a recycle re-runs. **Write the new fields there and
  nowhere else** — a second write site is how a recycled packet ends up without them (Review Note 4).
- **The new headings are output mechanics and belong in `DEFAULT_SYSTEM_PROMPT`, not `SHARED_RULES`**
  (ADR 0106 §4, VD12). `SHARED_RULES` is rendered into `claude_plugin/skills/feature-planning/SKILL.md`
  and the native path creates no packet; this task leaves both untouched.

## Steps

### Checkpoint A — the agent emits both, without disturbing what it already emits

1. **Format B gains two headings, placed *before* `## Spec Plan`** (Review Note 1 — `SPEC_RE` runs to
   `## Task File` and `TASK_RE` runs to the end of the output, so anything placed between them is
   swallowed into the spec or the task file):
   - `## Plain-language summary` — a few sentences for someone who will sign this without reading the
     spec: what changes for a user, and what it costs or risks. No file names, no module names, no
     jargon.
   - `## Alternatives considered` — zero to three approaches it seriously considered and did not
     choose, one per line as `- <alternative> — why not: <reason>`. **Omit the heading entirely when
     there were none**; an empty section invites the model to invent one.
   Say explicitly that these are in addition to, never a replacement for, the Spec Plan and Task File.
2. **`FeaturePlanResult` gains `plain_summary: str = ""` and `alternatives: List[Dict[str, str]]`**
   (entries `{"alternative": str, "why_not": str}`), and `_parse_plan_output` fills them with their
   own regexes, each bounded by the next `##` heading.
3. **A response carrying none of the new headings parses exactly as it does today** — same
   `spec_plan`, same `task_file`, same `status`, with the new fields empty. Keep the
   `if spec_match or task_match` detection condition unchanged; a malformed alternatives line is
   skipped with a warning naming it, never dropped silently and never allowed to fail the parse.

**Verify criteria 1–4 below in full before starting Checkpoint B.**

### Checkpoint B — the fields land on the artifacts a human signs

4. **`feature_spec_payload` gains `plain_summary` and `alternatives_considered`**, written in
   `_run_feature_planning` alongside `spec_markdown`. **Omit each key when the agent produced
   nothing** rather than writing `""` / `[]` — an absent key is what task `04` renders as "none
   given" (VD7).
5. **`summary` is untouched** (Review Note 3). It stays `spec_approval_summary(feature_request)`, it
   stays required, and `request_summary` on the approval keeps its current source.
6. **`FeatureSpecBuildApproval` gains the same two fields**, so the Inbox card — which reads
   `patch_data`, not the packet — can lead with the summary and offer the alternatives. Same
   omit-when-empty rule.
7. **`PACKET_TYPES["feature_spec"].optional_fields` gains `"plain_summary"` and
   `"alternatives_considered"`** (Review Note 10). `required_fields` is unchanged, no type is added
   or removed, and `verify_packet_wiring()` is not edited.

## Evaluation Criteria

**Criteria 1–4 are Checkpoint A and are verified before Checkpoint B begins.**

1. **A legacy response parses byte-identically** (Review Note 1 — verify this FIRST). Take a Format B
   response with only `## Spec Plan` and `## Task File`, parse it on `main` and on your branch, and
   paste both `FeaturePlanResult.spec_plan` and `.task_file` values with a `diff` of the two showing
   **no output**.
2. **The new headings parse into their own fields, and out of the old ones.** Parse a response
   carrying all four headings. Paste `plain_summary`, `alternatives`, `spec_plan` and `task_file`:
   the summary and alternatives text must appear in **neither** `spec_plan` nor `task_file`.
3. **Alternatives parse into pairs, and a malformed line is skipped loudly.** Feed three alternative
   lines, one of them missing the `— why not:` part. Paste the resulting list (**two** entries, each
   with a non-empty `alternative` and `why_not`) and the warning naming the skipped line.
4. **The shared rule block is untouched** (VD12, Review Note 6). Paste
   `git diff -- agent_core/agents/feature_planning.py | grep -c '^[-+].*SHARED_RULES'` ⇒ **0**, and
   `uv run python scripts/render_agent_rules.py --check` exit code ⇒ **0**.
5. **A real planning run writes both fields onto the packet.** Run `agent-cli plan --dossier-id …`
   against a stub client returning all four headings. Paste the `packets` row's `payload_json`
   showing `plain_summary`, `alternatives_considered`, **and** the unchanged `summary`,
   `acceptance_criteria` and `spec_markdown`.
6. **An agent that emits neither writes neither key.** Same run, stub returning only the two old
   headings. Paste `payload_json` — **no** `plain_summary` key and **no** `alternatives_considered`
   key (not `""`, not `[]`).
7. **A recycled packet carries them too** (Review Note 4). Recycle the packet from criterion 5
   (`decision: "recycle"` with a reason), let the regeneration job run against the stub, and paste
   the **superseding** packet's `payload_json` with both fields present and `supersedes` pointing at
   the original.
8. **The approval payload carries them.** Paste the `feature_spec_build` approval's `patch_data` from
   criterion 5 showing both fields beside the existing `spec_markdown` / `task_file_content` /
   `request_summary`.
9. **`summary` is unchanged.** Paste
   `git diff -- agent_core/cli/plan_build.py | grep -c 'spec_approval_summary'` ⇒ **0**.
10. **The registry change is additive only.** Paste `git diff -- agent_monitoring/packet_types.py` —
    it touches exactly one `optional_fields` tuple. Then run
    `python -c "from agent_monitoring.packet_types import verify_packet_wiring as v; print(len(v()))"`
    ⇒ **6**.
11. **Nothing structural was added.** Paste, all empty:
    `git status --porcelain alembic/versions/` and
    `git diff -- agent_monitoring/api/ | grep -c '@router\.\|@app\.'` ⇒ **0**.
12. **Test suite.** `uv run pytest` — report the real count against the baseline recorded before your
    first edit. No new tests (K7).
