# Task 01 — One persona roster

**Spec:** [The work request and its kind](../spec-plan.md) · unit **D15** · session **B1** (with `02`)
**Migration:** none. If you reach for `alembic revision` in this task, stop and report it.

## ⚠️ Before you start

- Read [ADR 0104](../../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §7 and its rejected alternatives, plus the spec's **VD2** and **Review Notes 5 and 7**.
- Record the baseline before your first edit:
  `uv sync --extra dev --extra monitoring && uv run pytest`. Expected **653 passed, 12 skipped**
  (D13 close-out, 2026-09-06). If yours differs, say so before starting.
- **Settle first:** the four current lists do not merely duplicate — they *disagree*, and the
  disagreement is the finding, not a typo. Read all four before deciding which is right:
  - `agent_monitoring/api/_helpers.py::DOSSIER_PERSONAS` — 7 (`business_stakeholder`,
    `product_manager`, `domain_expert`, `tech_lead`, `qa_test_owner`, `architect`, `ux_designer`)
  - `agent_monitoring/api/_helpers.py::ALLOWED_ORG_PERSONAS` — 1 (`sre_ops`), org-scoped by
    [ADR 0063](../../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)
  - `agent_core/agents/product_understanding.py::REQUIRED_PERSONA_VOCABULARY` — 8, the union of the
    two above, **hand-copied**
  - `docs/product/personas.md` — a **different** 8: it carries `developer` and `platform_admin`, and
    carries none of `architect`, `ux_designer`, `sre_ops`
- **The dossier-scoped / org-scoped split is real and stays.** `sre_ops` is an org slot, not a
  per-dossier claim (ADR 0063). One roster with a `scope` field, not one flat list that erases the
  distinction.
- **Where the roster lives is decided — `agent_monitoring/personas.py`, a new module** (VD12, closed
  2026-09-07). It is a sibling of `agent_monitoring/packet_types.py`, deliberately: that module is the
  proven precedent for a registry both halves read (`agent_core` imports it four times, cleanly), and
  the roster is the same kind of object. **This is not a fork** — do not put the roster inside
  `packet_types.py`, and do not leave it in `_helpers.py` for `agent_core` to reach into. The single
  existing `agent_core` → `agent_monitoring.api._helpers` import (`agent_core/cli/dossier.py:363`,
  `store_dossier_proposed_personas`) is an accidental shortcut, not a licence; this task must not add a
  second one.
- **`developer` and `platform_admin` are not being added** to the ratifiable vocabulary (VD2).
  `developer` is real in the `code_correction_patch` / `code_correction_pr` approval types but has
  never been a ratifiable dossier persona; `platform_admin` is a separate auth boundary
  (`docs/vision/components/platform-operations.md`) that has never been built. Record both truthfully;
  add neither.

## Steps

1. **Author the roster in `docs/product/personas.md`.** Replace the current per-persona prose sections'
   scattered ownership claims with one table that is the source of truth: `key`, display name,
   **scope** (`dossier` | `org`), **Owns**, **Does not normally own**, and the existing built/not-built
   status marker. Nine rows: the eight the code has today plus `security_compliance`. Keep the
   `developer` / `platform_admin` rows in a clearly separated *documented but not a ratifiable persona*
   block below the table, with one sentence each saying where they *are* real.
   - **"Does not normally own", never "never owns"** (VD2). Every org has exceptions, and an absolute
     rule is one people quietly route around.
2. **Create the one runtime constant in the new module `agent_monitoring/personas.py`** (VD12) — a
   single ordered structure carrying each persona's key and scope, the transcription of step 1's table,
   in the style `packet_types.py` uses for `PACKET_TYPES`: a frozen registry that transcribes an
   authored decision and does not choose it, with a module docstring that says so, names this task, and
   names `docs/product/personas.md` as the authored source. Add a frozen-dispatch lookup that raises
   `ValueError` naming the legal keys, matching `get_packet_type_spec`.
   - **`agent_monitoring/personas.py` imports nothing from `agent_monitoring/api/`.** It is a leaf that
     both halves read; a registry that imports the API layer is not one.
3. **Derive the three existing names from it.** `DOSSIER_PERSONAS` and `ALLOWED_ORG_PERSONAS` become
   derivations (filtered by scope), not literals. Keep both names — they are referenced across
   `_helpers.py`, `_app.py` and the tests, and renaming them is churn this task does not need.
4. **Derive the agent's vocabulary from it too.** `REQUIRED_PERSONA_VOCABULARY` in
   `agent_core/agents/product_understanding.py` stops being a hand-copied `frozenset` literal and
   becomes a derivation from `agent_monitoring.personas` — the same import shape
   `agent_core/packet_admission.py` and `agent_core/cli/plan_build.py` already use for
   `agent_monitoring.packet_types`.
   - **The seam is settled (VD12); do not re-derive it.** If, while implementing, you find a reason the
     new module cannot be a leaf both halves read, that is a **changed** decision, not a choice to make
     quietly: [guardrails](../../../../product/guardrails.md) K1 — stop and raise an ADR.
5. **Add `security_compliance`** to the roster with `scope=dossier`. Per **Review Note 5** it joins the
   *vocabulary* only: no entry in `RATIFIED_PERSONA_APPROVAL_GATE`, no entry in
   `RATIFIED_PERSONA_SECTION_FLIP`, no `CONDITIONAL_SECTION_PERSONA` row, no new approval type. It
   becomes requestable by `compute_required_personas` in `tasks/03`; it opens nothing on its own.
   - `SECTION_ACCOUNTABLE_PERSONA` maps arc42 sections to personas and is transcribed from
     `spec-ontology.md` § Section ownership (ADR 0092 §5). **Do not reassign a section to
     `security_compliance` here** — that is a `spec-ontology.md` change and a separate decision.
6. **Update the docstring that is currently false.** `_helpers.py::persona_packet_type_map()` claims
   "a seventh packet type, or a renamed persona, needs no edit to a second list — this is the one
   derivation." That is true of packet types and was never true of personas. After this task it is
   true of both; say so, and name this task.
7. **Reconcile the doc sections the `docs_sync` hook names.** At minimum `docs/product/personas.md`
   (rewritten in step 1) and `docs/constitution/product/map/` — the roster is a public surface and a
   new module is a module edge.

## Evaluation Criteria

Every one of these is verified with a real signal before `tasks/02` starts.

1. **The persona keys appear literally once in Python.**
   `grep -rn "business_stakeholder" --include=*.py agent_core/ agent_monitoring/ | grep -v tests` — the
   only *definition* hit is the new roster; every other hit is a usage (a dict key mapping a persona to
   a gate, a comparison, a comment), and no hit is a second membership list. Same for `ux_designer` and
   `sre_ops`. Paste the real output.
2. **The roster lives in the decided place and both halves read it.**
   `python -c "import agent_monitoring.personas as p; print(p.__file__, len(p.PERSONAS))"` prints the
   new module's path and **9**. `python -c "import agent_core.agents.product_understanding"` succeeds
   with `agent_monitoring.api` never imported (check with `-X importtime` or by asserting
   `'agent_monitoring.api' not in sys.modules` after the import). Paste both.
3. **The three derived names are derivations, not literals.**
   `python -c "from agent_monitoring.api import _helpers as h; print(h.DOSSIER_PERSONAS, h.ALLOWED_ORG_PERSONAS)"`
   prints 8 dossier-scoped keys (the 7 that exist today plus `security_compliance`) and
   `('sre_ops',)`. `python -c "from agent_core.agents.product_understanding import REQUIRED_PERSONA_VOCABULARY as v; print(sorted(v), len(v))"`
   prints **9** keys, and the module source contains no `frozenset({` literal of persona names.
4. **No new unconditional gate.**
   `python -c "from agent_monitoring.api._helpers import RATIFIED_PERSONA_APPROVAL_GATE as g, DOSSIER_GATE_TYPES as t; print(sorted(g), t)"`
   is **unchanged from before this task** — four entries, four gate types. `security_compliance` appears
   in neither.
5. **The packet-wiring invariant still holds.**
   `python -c "from agent_monitoring.packet_types import verify_packet_wiring as v; print(v())"` prints
   all six type names and raises nothing.
6. **`personas.md` and the code agree, checked mechanically.** A one-liner that reads the nine keys out
   of the roster constant and greps each for a matching row in `docs/product/personas.md` reports nine
   matches and zero misses. Paste it and its output.
7. **The seam holds, and the existing wart did not grow** (VD12).
   `grep -rn "agent_monitoring.api" --include=*.py agent_core/` returns exactly what it returned at the
   start of the task — in particular still **one** functional import
   (`agent_core/cli/dossier.py:363`, `store_dossier_proposed_personas`), every other hit a comment or
   docstring. Paste the before and after.
   Then `grep -n "agent_monitoring.api\|from agent_monitoring import" agent_monitoring/personas.py`
   returns **nothing** — the new registry is a leaf. Paste it.
8. **Test suite.** `uv run pytest` — report the real count against the recorded baseline. No new tests
   (K7). A test that fails because it asserted a 7-tuple is a **real** signal about this change: fix
   the assertion and say in the log that you did.
