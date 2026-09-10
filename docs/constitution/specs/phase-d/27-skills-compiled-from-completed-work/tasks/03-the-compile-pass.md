# Task 03 — The compile pass: bounded, input-gated, class C, fired at terminal close only

**Spec:** [phase-d/27](../spec-plan.md) · unit **D18** · stream `agent-context`
**Governing ADR:** [0112](../../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §4, §5, §6
**Migration:** **none.** Both tables exist after `tasks/01` and `tasks/02`.
**Session:** the first half of **session C**, grouped with [`04`](04-runtime-materialization.md).
`04` may not start until **all twelve** of the Evaluation Criteria below are verified with real
signals — as you finish them, not at the end in one pass.

## ⚠️ Before you start

- Read [ADR 0112](../../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)
  §4, §5 and §6; [ADR 0083](../../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md);
  [ADR 0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md);
  [ADR 0049](../../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) §3;
  [ADR 0105](../../../../../decisions/0105-no-refactor-cleaner-and-no-doc-updater-agent-the-functions-are-already-placed.md);
  and the spec's **VD7, VD8, VD9, VD10** and **Review Notes 2, 4, 5, 7, 8**.
- **Read `agent_core/packet_shape_review.py` in full first.** It is the built template for everything
  this task does — the input dataclass, the import-time field-set guard, the single capped call, the
  timeout, the "every failure raises its own error type" contract. Reuse it; do not re-derive it.
- Read `agent_core/baseline_deriver.py::canonical_json` (the digest input canonicalisation ADR 0049 §3
  already uses) and `agent_core/agents/session_digest.py`'s prompt-version marker convention.
- Record the baseline `uv run pytest`, and `claude plugin validate --strict` too — `04` needs a real
  before-value and this is the session that starts.
- Confirm `tasks/01` and `tasks/02` are both done and `uv run alembic current` shows `0050` at head.
  **Write no migration in this session** — the spec has none left.
- **Settled, do not re-open:** this is **not an agent** (VD7 — ADR 0105 refused that shape once
  already); it compiles **at terminal close only** (VD8 — never per step, never on a timer); it writes
  **page 6 and the per-agent skills, and nothing else** (VD9); nothing it writes is signed or a gate
  (VD10).

## Steps

1. **Create `agent_core/skill_compiler.py`.** A closed, enumerated input dataclass —
   the `work_kind`, the `experience_entries` for that kind (already selected by the caller), the
   current `learned:<kind>` page, the five authored pages **as read-only context**, the agent key, and
   that agent's current skill body. **No database handle, no repository path, no tool loop, no network
   reach beyond the one model call** (VD7). Add the late import-time guard over the dataclass field set
   that `packet_shape_review.py` uses, so the gate fails loudly if the field set drifts (Review Note 4).
2. **Two bounded calls at most, both class C.** One produces the `learned:<kind>` page body; one
   produces a compiled skill body for a given agent key from the wiki plus that agent's seed. Each is a
   single size-capped `LLMClient.call` wrapped in a timeout — no retries, no fan-out. Register the
   agent key `skill_compile` in **class C** under
   [ADR 0069](../../../../../decisions/0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md);
   it is not a new class.
3. **The write target is structurally narrow.** The pass returns bodies; the caller writes them via
   `upsert_wiki_page` with `origin='compiled'`, and `tasks/02`'s `AUTHORED_PAGE_KEYS` guard already
   raises on the five. **The pass is never handed a writer for pages 1–5** (Review Note 2) — passing
   them as read context is correct and intended.
4. **Gate on `input_digest`, exactly as ADR 0049 §3 does.** `input_digest = "sha256:" +
   sha256(canonical_json(input_document) + "\n" + prompt_version)`. If it equals the stored
   `wiki_pages.input_digest`, the compile is a **no-op**: no model call, no version bump, no write
   (VD8).
5. **Fire at terminal close only.** The `event='closed'` / `event='killed'` write from `tasks/01`
   enqueues one `compile-skills` job via the existing `create_job` path, executed by the orchestrator
   as `agent-cli` — the hosted backend does not make the model call
   ([ADR 0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md),
   ADR 0049 §3's Stage 2 shape). **An `event='recycled'` write enqueues nothing** (VD6/VD8).
6. **Add `agent-cli compile-skills`** as the job's entry point, taking the tenant and work kind.
7. **Fail open, everywhere.** No credentials, a timeout, an unreachable model, an off-contract reply —
   each raises the module's own error, the job logs and exits non-zero, and **the previous page 6 and
   the previously compiled skills stand**. Nothing here may propagate into the close path (Review
   Note 5). Explicitly unlike [ADR 0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
   §4's hard-fail, and for ADR 0049 §3's stated reason.
8. **Reconcile the docs the hook names**; add the `map/` rows for the new module, the new CLI command,
   the new job type and the `skill_compile` agent key. No new tests (K7); run the suite.

## Evaluation Criteria

1. `python -c "import agent_core.skill_compiler as m; import dataclasses; print([f.name for f in
   dataclasses.fields(m.<InputClass>)])"` prints exactly the enumerated field set from Step 1 — and
   **none of** `conn`, `db`, `repo_root`, `session`, `tenant` as a handle. Paste the list.
2. `grep -nE "sqlite3|psycopg|agent_monitoring|subprocess|requests|httpx|Path\(" agent_core/skill_compiler.py`
   returns **nothing** (VD7, Review Note 4).
3. Mutating the input dataclass's field set makes **import** fail. Demonstrate the raised error.
4. `grep -c "\.call(" agent_core/skill_compiler.py` is **≤ 2**, each within a timeout — quote both call
   sites (VD7).
5. `skill_compile` appears in the class-C list of the routing config and in **no other class** — paste
   the grep.
6. **The no-op gate holds:** run the compile twice over identical inputs. The second run makes zero
   model calls and leaves `wiki_pages.version` and `updated_at` unchanged for every touched row. Paste
   the before/after rows (VD8).
7. **Pages 1–5 are untouched by a compile.** After a compile, the five authored rows' `version`,
   `body_md` hash and `origin` are identical to before. Paste the comparison. Then demonstrate the
   guard: a direct compiled write against one of the five raises (Review Note 2).
8. **A compile produces `learned:<kind>` for the observed kind only.** After one compile of a
   `feature`-kind close, exactly one `learned:` page exists and its key is `learned:feature`
   (VD9).
9. **Failure is safe.** With `LLMClient` credentials removed, the `compile-skills` job exits non-zero
   and **`wiki_pages` is byte-identical to before**. Paste the exit code and the comparison
   (Review Note 5).
10. **A recycle enqueues nothing.** Trigger a recycle and show the jobs table gains no `compile-skills`
    row (VD8).
11. **The empty tenant degrades correctly.** With zero `experience_entries`, the compile is a no-op and
    every agent's skill row is still its seeded text — not blank, not partial (Review Note 7).
12. `uv sync --extra dev --extra monitoring && uv run pytest` — report the real count.
