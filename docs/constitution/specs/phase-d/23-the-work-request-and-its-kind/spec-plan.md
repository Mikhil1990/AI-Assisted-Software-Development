# Spec Plan: The work request and its kind

**Unit:** D15 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-07 · unit D15 · stream `agent-context` · pytest **653 passed, 12 skipped** (unchanged across all three task files; no new tests, K7). Three task files across two sessions (B1: `01`+`02` — 2026-09-07; B2: `03` — 2026-09-07), **exactly one migration in the whole spec** (`0047`, in `tasks/02`). [ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md); VD1–VD12. The persona-anchored **workflow-definition layer** that opened this session is **rejected on the record** (ADR 0104 §8) — order is the one thing the eight work kinds do not vary, participation is already data (ADR 0100), and steps-as-rows would dissolve `verify_packet_wiring()`'s static call-site resolution. What this builds instead: a human-written **work request** with a kind label landing on the *existing* level-1 approval (no third mandatory stop, ADR 0094 §7 preserved), the kind and text as two more labelled inputs to `compute_required_personas` (a seed, never a kind→persona lookup table), level-1 resolvable by any ONE of `architect｜product_manager｜tech_lead` (plus the org-admin substitute, never all three — not multi-signature) with the requester refused even as an admin substitute, and four disagreeing hand-written persona lists collapsed into one authored roster with `security_compliance` added. See [status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) 2026-09-07 B1 + B2 entries.

---

## Start here

A human can raise a **work request** (free‑text + kind label) that opens the existing level‑1 approval instead of creating a new stop. The kind and text seed `compute_required_personas`, and the level‑1 signer set widens to architect · product_manager · tech_lead (plus admin substitute). Four divergent persona lists are collapsed into a single authored roster, adding the `security_compliance` persona. The request surface replaces the previous PR‑only endpoint and makes `pr_url` optional. No workflow‑definition layer is introduced.

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | one, in `02` | `01` collapses four persona lists into one derived roster and adds `security_compliance`; `02` is the request object that the roster's `owns` column is immediately used by. `01` alone ships a refactor with nothing consuming it. **`01`'s Evaluation Criteria are verified in full before `02` starts** — a session that reaches the migration with the roster unverified has already failed |
  | **B2** | `03` | none | The kind reaches the LLM pass and the level-1 gate widens. Separate because it touches a prompt, an approval's eligibility rule and the SPA in one step, and because `02`'s migration must be verified on a real database first |
| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-one-persona-roster.md) — one authored roster in a new leaf module `agent_monitoring/personas.py` (VD12), with an `owns` / `does not normally own` column; every runtime persona list derived from it; `security_compliance` added; `personas.md` reconciled to what the code actually has | none |
| [`02`](tasks/02-the-work-request-and-its-kind.md) — `dossiers` gains `work_kind`, `request_text`, `requested_by`; the open route requires a write-up and a kind and makes `pr_url` optional; an intake surface that is not repo settings | **one** (`0047`) |
| [`03`](tasks/03-the-kind-seeds-the-computation-and-level-1-widens.md) — the kind and the text reach `compute_required_personas`; the level-1 gate shows the write-up, accepts a kind correction, and becomes resolvable by an eligible set rather than one slot | none |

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

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
