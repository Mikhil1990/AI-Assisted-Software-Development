# Spec Plan: The work request and its kind

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D15 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** [phase-d/19](../19-typed-handoff-packets/spec-plan.md) / D10 — specifically [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)'s computed-and-ratified persona set, which this unit **feeds** rather than replaces. Built 2026-09-06. Independent of D11/D12/D13, all built.
**Governing ADR:** [0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md). **Read it in full before writing anything — §1, §2 and §8 are the three places a task will look like it may take a cheaper branch and may not.**
**Status:** `built` · 2026-09-07 · unit D15 · stream `agent-context` · pytest **653 passed, 12 skipped** (unchanged across all three task files; no new tests, K7). Three task files across two sessions (B1: `01`+`02` — 2026-09-07; B2: `03` — 2026-09-07), **exactly one migration in the whole spec** (`0047`, in `tasks/02`). [ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md); VD1–VD12. The persona-anchored **workflow-definition layer** that opened this session is **rejected on the record** (ADR 0104 §8) — order is the one thing the eight work kinds do not vary, participation is already data (ADR 0100), and steps-as-rows would dissolve `verify_packet_wiring()`'s static call-site resolution. What this builds instead: a human-written **work request** with a kind label landing on the *existing* level-1 approval (no third mandatory stop, ADR 0094 §7 preserved), the kind and text as two more labelled inputs to `compute_required_personas` (a seed, never a kind→persona lookup table), level-1 resolvable by any ONE of `architect｜product_manager｜tech_lead` (plus the org-admin substitute, never all three — not multi-signature) with the requester refused even as an admin substitute, and four disagreeing hand-written persona lists collapsed into one authored roster with `security_compliance` added. See [status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) 2026-09-07 B1 + B2 entries.

---

## Start here

- **What this delivers, in one sentence:** a human — any persona, not only an admin — can raise a
  **work request** (free text + a kind label from a dropdown), that request opens the *existing*
  level-1 approval rather than a new stop, the kind and the text seed
  `compute_required_personas`, and the eight persona names stop being hand-copied into four
  disagreeing lists.
- **What is genuinely absent today, verified 2026-09-07:**
  1. `db.create_dossier(conn, dossier_id, org_id, product_id, pr_url)`
     (`agent_monitoring/db_sqlite.py:1510`) has **no field saying what kind of work this is.** A bug,
     a hotfix and a payments rewrite are the same row.
  2. `POST /api/orgs/{org_id}/repos/{repo_id}/dossiers` (`agent_monitoring/api/_app.py:3834`) accepts
     a `pr_url` and nothing else — **no write-up** — and the only surface that calls it is a button
     inside repo settings (`agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx`).
  3. The eight personas are hand-listed in **four** places that disagree:
     `_helpers.py::DOSSIER_PERSONAS` (7) + `ALLOWED_ORG_PERSONAS` (1),
     `agent_core/agents/product_understanding.py::REQUIRED_PERSONA_VOCABULARY` (8, hand-copied), and
     `docs/product/personas.md` (a **different** 8). `persona_packet_type_map()`'s docstring already
     claims a renamed persona needs no second edit; that claim is false.
  4. **`security_compliance` exists nowhere** — not in code, not in `personas.md`'s eight. Two of the
     eight work kinds have no accountable persona.
- **What is emphatically NOT absent, and must not be rebuilt.** Participation is already dynamic:
  [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  computes the required persona set per feature, over-inclusively, and a named human ratifies it at
  level-1, with every persona gate conditional on it. This spec **adds two inputs to that
  computation**. A task that finds itself writing a second persona-selection mechanism has gone wrong.
- **Read before writing anything:**
  [ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  in full; [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  §1/§3/§4; [ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §7; this spec's **Review Notes**; the task file for the step you are on; and the last two entries of
  [status/agent-context.md](../../../../status/agent-context.md).
- **Three task files, grouped into two sessions** ([CLAUDE.md §2](../../../../../CLAUDE.md) permits a
  spec to group its task files, and this spec does):

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | one, in `02` | `01` collapses four persona lists into one derived roster and adds `security_compliance`; `02` is the request object that the roster's `owns` column is immediately used by. `01` alone ships a refactor with nothing consuming it. **`01`'s Evaluation Criteria are verified in full before `02` starts** — a session that reaches the migration with the roster unverified has already failed |
  | **B2** | `03` | none | The kind reaches the LLM pass and the level-1 gate widens. Separate because it touches a prompt, an approval's eligibility rule and the SPA in one step, and because `02`'s migration must be verified on a real database first |

  **The group is the session unit — do not take more than the group.**
- **Exactly one migration in this spec** (`tasks/02`). If `tasks/01` or `tasks/03` reaches for
  `alembic revision`, stop and report it.
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before your first
  edit. D13 closed at **653 passed, 12 skipped** (2026-09-06). If yours differs, say so before starting
  rather than absorbing it.
- **Out of scope, named so a task does not drift into it:**
  - **Any workflow-definition layer** — no DAG, no workflow table, no workflow-instance row, no
    cursor, no "what runs next" resolver, no per-work-kind pipeline, no workflow-authoring UI. ADR 0104
    §8 rejects this on the record and names the one condition that reopens it. The orchestrator stays a
    queue of `agent-cli` invocations. **This is the single most likely drift in this spec.**
  - **An `activity` entity** between persona and packet (ADR 0104 rejected alternatives; it would be
    1:1 with `PACKET_TYPES` today).
  - **A seventh packet type.** The six are frozen (ADR 0099 §3). A work kind is not a packet type.
  - **A kind → persona-set lookup table** (VD3). The kind is an input to a computation, never a map to
    an answer.
  - **Any new approval type or any new mandatory human stop.** ADR 0094 §7's two stops are preserved,
    not raised (VD5).
  - **Changing what makes a feature yellow**, or any code that branches on yellow to refuse work
    (ADR 0039, ADR 0099 §4).
  - **Touching the admission boundary.** D11/D13 closed it one day before this spec was written; no
    task here calls, wraps or bypasses `require_admitted_packet`.
  - **Removing or pausing any automatic analysis** — the PR-triggered Change Impact run, the
    `pr_review` gate, incident ingestion and the Track C read-only passes all keep running unchanged
    (ADR 0104 §6, VD9).
  - **Giving the reactive arc its own `compute_required_personas` call site** (VD9).
  - **`developer` and `platform_admin`.** They are in `personas.md` and in no runtime persona list;
    `platform_admin` is a separate auth boundary that has never been built. `tasks/01` records their
    status truthfully and adds neither to the ratifiable vocabulary (VD2).

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-one-persona-roster.md) — one authored roster in a new leaf module `agent_monitoring/personas.py` (VD12), with an `owns` / `does not normally own` column; every runtime persona list derived from it; `security_compliance` added; `personas.md` reconciled to what the code actually has | none |
| [`02`](tasks/02-the-work-request-and-its-kind.md) — `dossiers` gains `work_kind`, `request_text`, `requested_by`; the open route requires a write-up and a kind and makes `pr_url` optional; an intake surface that is not repo settings | **one** (`0047`) |
| [`03`](tasks/03-the-kind-seeds-the-computation-and-level-1-widens.md) — the kind and the text reach `compute_required_personas`; the level-1 gate shows the write-up, accepts a kind correction, and becomes resolvable by an eligible set rather than one slot | none |

---

## Verified Decisions

All closed 2026-09-07 with the user, in session. **A task file states these; it never re-opens one as
a fork.**

| # | Decision |
|---|---|
| **VD1** | **There is no workflow-definition layer.** The proposal that opened this session — workflows as data, anchored on personas and skills — is rejected on the record ([ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §8 and its rejected alternatives), principally because `packet_types.py::verify_packet_wiring()`'s static call-site resolution — the invariant D13 shipped on 2026-09-06 — cannot survive steps becoming rows. The condition that would reopen it is named in §8 and nowhere else. |
| **VD2** | **One authored persona roster** in `docs/product/personas.md` is the source; `DOSSIER_PERSONAS`, `ALLOWED_ORG_PERSONAS` and `REQUIRED_PERSONA_VOCABULARY` all derive from one runtime constant. `security_compliance` is **added**. `developer` and `platform_admin` are **not** added to the ratifiable vocabulary — they are recorded truthfully as documented-but-unwired. Each roster entry carries what the persona **owns** and what it **does not normally own** — "not normally", never "never": every org has exceptions, and an absolute rule is one people quietly break. |
| **VD3** | **The kind is a seed, not a rule.** `work_kind` is an *input* to `compute_required_personas`, never a lookup table mapping kind → persona set. A table would re-introduce ADR 0100's fixed list one level up and would staff a payments bug and a typo bug identically. |
| **VD4** | **The kind is human-set at intake and never computed.** No agent derives, defaults or infers it. It is the one field that would let a pass reduce its own oversight, which [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3 forbids. The vocabulary is `feature · enhancement · bug · incident · security · tech_debt · hotfix · compliance · other`, bounded, with `other` as a real escape hatch that contributes no seed. |
| **VD5** | **The write-up IS the level-1 approval.** No separate admin-accepts-the-request step. Intake adds *content* to the existing first touchpoint; it does not add a second one. [ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7's cap of two mandatory stops is preserved and is **not** superseded. |
| **VD6** | **A hotfix never skips level-1.** It gets a thin one — an empty ratified set is a legal answer (ADR 0100 §3) — so an urgent fix is one approve click by one person. Speed comes from the set being empty, never from the stop being absent. No `--force`, no `skip_level_1`, no kind-conditional bypass. |
| **VD7** | **Level-1's eligible signer set widens** from `architect` alone to `architect · product_manager · tech_lead`, plus the org admin as the existing tier-1b substitute (ADR 0045 §5). Deciding what to work on is collaborative; routing it to one slot is how a queue stalls behind one holiday. |
| **VD8** | **Any ONE eligible signer resolves it — this is not multi-signature.** The gate is visible and actionable to several people; requiring all of them would be four mandatory stops under one name and would defeat VD5. `approvals.resolved_by` records which of them acted, unchanged. **The requester may not resolve their own request** — same rule as the existing self-raise refusal on urgency. |
| **VD9** | **Automatic analysis keeps running and never creates work.** The PR-triggered Change Impact run, the `pr_review` gate (ADR 0064), incident ingestion and Track C's read-only passes are untouched. "Nothing is automatically triggered" governs the creation of work, not the act of looking. When an automatic pass finds something, a human writes it up and labels it — that is how the reactive arc reaches a participation model, rather than by getting a second `compute_required_personas` call site. |
| **VD10** | **The admin's role at intake is bookkeeping** — slot assignment, org config, substitute when nobody eligible can act. The admin is whoever joined first (ADR 0045) and may not be technical; they are not the default decider on which engineers must review a change. |
| **VD11** | **`pr_url` becomes optional on the open route.** A bug report, an incident write-up and a compliance change are not pull requests, and the current signature makes them unrepresentable. Sections 11/10's "waiting for a PR" partial state already exists (`cmd_open_dossier` handles a PR-less dossier today) — this spends an affordance that is already built, it does not add one. |
| **VD12** | **The one persona roster lives in a new module, `agent_monitoring/personas.py`** — a sibling of `agent_monitoring/packet_types.py`, which is the proven precedent for a registry both halves read (`agent_core` imports it four times, cleanly). It imports nothing from `agent_monitoring/api/`; it is a leaf. **Rejected:** folding the roster into `packet_types.py` (that module carries D13's admission invariant and its remit must not grow), and leaving it in `_helpers.py` for `agent_core` to import (the single existing `agent_core` → `agent_monitoring.api._helpers` import at `agent_core/cli/dossier.py:363` is an accidental shortcut, and blessing it would make the runtime half — the half that ships into a customer's own machine — non-separable from the hosted API). |

---

## Review Notes

**Read these now, not at review time.** Each is a regression that passes a naive reading of the
success criteria.

1. **A kind → persona map is the cheap branch, and it will look like the obvious implementation.**
   `{"bug": ["developer", "qa_test_owner"], ...}` is five lines, is testable, and is wrong (VD3). The
   kind goes into the prompt's input; it does not select the output. A reviewer greps for a dict
   literal keyed on the kind vocabulary and fails the task if one exists.
2. **"The kind is human-set" must survive the ingress paths.** `plan --from-ticket` mints a
   `feature_intent` from an ADO work item; a task may be tempted to map the ticket's own type field to
   a `work_kind`. That is an agent deriving the kind (VD4). An ingress-created request carries **no**
   kind until a human sets one, and the level-1 screen is where they do it.
3. **Widening the level-1 signer set must not widen anything else.**
   `_require_assigned_or_substitute` is shared by every dossier gate. Widening it in place would make
   `feature_scope`, `feature_spec`, `test_coverage` and `ux_intent` resolvable by three personas
   apiece, which silently deletes ADR 0100's whole point. The widening belongs to the
   `level_1_decision` type only.
4. **`other` must not become an error path.** A requester who picks `other` gets a working request
   that seeds nothing extra — not a 422, not a "please pick a real kind" nudge, not a silent coercion
   to `feature`.
5. **Adding `security_compliance` to the vocabulary must add no unconditional gate.** Every persona
   gate has been conditional on the ratified set since ADR 0100 §4; that is exactly what makes this
   one-line-cheap. A task that gives the new persona its own always-open approval has raised
   ADR 0094 §7's cap and needs a superseding ADR it does not have.
6. **`pr_url` becoming optional must not make it *meaningless*.** Sections 11 and 10 legitimately read
   `waiting_for_pr`; a request with no PR must land in that existing partial state, not in `error` and
   not in a fabricated "complete".
7. **The derived roster must actually be derived.** A "single source" that is a new constant which the
   three old lists are updated to *match* is the same four-list problem with an extra list. After
   `tasks/01`, adding a persona is one edit, and a `grep` for the persona keys finds them literally
   once in Python.
8. **The intake surface is not a workflow builder.** A dropdown and a textarea. If a task starts
   drawing stage pickers, persona orderers or step editors, it has crossed into VD1's rejection.
