# tasks/01 — The routing table, the question kinds, and the producer's kind tag

**Unit:** U16 · **Spec:** [../spec-plan.md](../spec-plan.md) · **Session:** A · **Stream:** `agent-context`
**Governing ADRs:** [0197](../../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§2/§3/§5 · [0106](../../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)
(rendered rules) · [0108](../../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
VD3 (degradation discipline)

## ⚠️ Before you start

- Read [ADR 0197](../../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
  in full, plus the spec plan's §Verified Decisions 1–4. **A closed decision is not a choice.**
  In particular: the stored type value stays `planning_question`; the routing table keys on the
  producing stage, not the resolved approval type; reserved rows are **not** pre-written.
- The routing table lives in `agent_monitoring/personas.py`, next to `PERSONAS` — nowhere else.
  `QUESTION_PERSONA_VOCABULARY` in `agent_core/agents/feature_planning.py` is **deleted** as an
  independent constant; its readers derive from the routing module.
- The import direction is established: `agent_core → agent_monitoring.personas`
  (`product_understanding.py:14`). Do not invert it.
- The prompt's vocabulary prose is **rendered** (`scripts/render_agent_rules.py`, ADR 0106) —
  never hand-edited to name personas or kinds literally.
- Record the test baseline before your first edit: `uv sync --extra dev --extra monitoring &&
  uv run pytest` (no new committed tests, K7 — the baseline is for the session log's before/after).

## Steps

1. **Author the routing module content in `agent_monitoring/personas.py`:**
   - `QUESTION_KIND_OWNERS`: the seven kinds → their owning personas, exactly per the spec's
     Verified Decision 3 (`product_intent`→`{product_manager}`, `business_rule`→
     `{domain_expert}`, `scope_priority`→`{business_stakeholder}`, `technical`→
     `{tech_lead, architect}`, `test_adequacy`→`{qa_test_owner}`, `ux`→`{ux_designer}`,
     `security_constraint`→`{security_compliance}`).
   - `TECHNICAL_PERSONAS = {"tech_lead", "architect", "qa_test_owner", "security_compliance"}`.
   - `GATE_QUESTION_ROUTING`: `{"plan": <row>, "level-2": <row>}` where a row is
     `{persona: frozenset(kinds)}` admitting **all eight roster personas, each restricted to
     their own kinds** (`KIND_OWNERS` inverted). No other stage keys.
   - Derive `TECHNICAL_KINDS` from the owners map — never hand-copy it.
2. **Write the import-time invariants** as module-load checks (raise on violation), one check
   per invariant from ADR 0197 §2: personas ⊆ `PERSONAS`; kinds ⊆ `QUESTION_KIND_OWNERS`; every
   persona's kinds ⊆ their own kinds; `qa_test_owner` admits only `test_adequacy`; kinds in
   `TECHNICAL_KINDS` only on `TECHNICAL_PERSONAS` members.
3. **Producer prompt + parser** (`agent_core/agents/feature_planning.py`):
   - Replace the hand-written persona vocabulary prose in `SHARED_RULES`/`DEFAULT_SYSTEM_PROMPT`
     with text naming the tag format `- [persona|kind] question` and rendering the admissible
     persona|kind pairs from the routing module; run `uv run python
     scripts/render_agent_rules.py` to land the rendered rules (check `git diff` shows the
     rendered files, not a hand edit).
   - Land the **purpose rules** in the same rendered block ([ADR 0199](../../../../../decisions/0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md)
     §2): questions are framed in the feature's own accumulated record — the Prior clarifying
     answers, Past incidents, `dossier_learnings` and the Feature Brief the context already
     carries — and pass three tests before being asked: **settled?** (the record answers it —
     use and cite the record, never re-ask); **inferable?** (the context or artifact inputs
     answer it — proceed and state the assumption); **purposeful?** (say what the answer
     changes — a question whose answer would not alter this gate's artifact is not asked).
     Rendered from the routing module's rules text, never hand-copied into the prompt file.
   - Update `_QUESTION_LINE_RE` and the parse loop for the `[persona|kind]` tag: both parts
     validated against the routing module; out-of-vocabulary persona **or** kind → keep the
     question, set persona=None and kind=None, log the existing-style warning (ADR 0108 VD3).
     A question dict gains `"kind": Optional[str]` (absent key when None — the A7 omit-when-
     empty pattern).
4. **Widen the `FeaturePlanResult.questions` doc comment** (`agent_core/context/context_bus.py:152`)
   for the kind field — a comment change, the shape is already `List[Dict[str, Any]]`.
5. **Scratch-verify** (script, deleted after — the phase-b/58–61 precedent): import
   `agent_monitoring.personas` (module loads clean = invariants pass); mutate a copy of the
   routing dict to violate each invariant and confirm the check function raises; parse a sample
   Format A output with mixed valid/invalid tags and confirm the degradation and kept-question
   behaviour; parse a legacy output (`[persona]` tags, no kinds) and confirm byte-identical
   question dicts modulo the absent `kind` key.

## Evaluation Criteria

- `uv run python -c "import agent_monitoring.personas"` exits 0 with all invariants live — and
  the scratch script proves each invariant raises when its row is violated (5 named cases,
  5 raised violations).
- `GATE_QUESTION_ROUTING` has exactly the keys `plan` and `level-2`, each admitting exactly the
  eight roster personas, each persona's kinds a subset of their own kinds — printed by the
  scratch script and matching the spec's Verified Decision 3 line for line.
- The parser's degradation is proven: an out-of-vocabulary persona tag and an out-of-vocabulary
  kind tag each keep the question with persona/kind unset (scratch script output shows the
  question text preserved and both fields None); a valid tag round-trips with the kind attached.
- The rendered prompt files carry no hand-written persona list (the rendering script's output
  is the only diff in them; `git diff` confirms) **and** carry the three purpose tests
  (settled? inferable? purposeful?) with the framing instruction — grep the rendered rules for
  all three test names plus "feature's own record" ([ADR 0199](../../../../../decisions/0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md)
  §2); the routing module exports the rules text the renderer reads.
- `uv run pytest` exits 0 with the session's before/after count recorded in the implementation
  log entry.

## Close the loop

Append **one** dated entry to `docs/status/phase-b-implementation-log.md` (this is a spec-lane
session) — date, spec, task file, steps done, criteria verified and by what signal, test counts
before/after, files touched. Never `direction-wedge.md` for a build event; never a second diary.
