# Spec Plan: Mandatory packet inputs — the admission check that makes the boundary real

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D11 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** [phase-d/19](../19-typed-handoff-packets/spec-plan.md) / D10 — **all seven task files, built and verified.** There is nothing to admission-check against until packets exist, are typed, are signable and have a ratified required set. **Do not start this spec early.**
**Governing ADR:** [0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md). **Read it in full before writing anything.**
**Status:** `built` · 2026-09-06 · unit D11 · stream `agent-context` · pytest **653 passed, 12 skipped** (unchanged across all three task files; no new tests, K7). Three task files across two sessions (B1: `01`+`02` — 2026-09-06; B2: `03` — 2026-09-06), no migration. [ADR 0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md); VD1-VD6 in the spec. One shared **fail-closed** check — `agent_core/packet_admission.py::require_admitted_packet` (exactly one validation function) — reached from **both** doors: `agent-cli build` calls it inline, and the `claude_plugin` `feature-planning` / `feature-build` skills call it via the new deterministic `agent-cli admit-packet` command. Byte-identical four-part refusal from either door; no skip / force / offline flag anywhere. **Partial by deliberate decision (option A, B2):** headless `agent-cli plan` (`feature_intent`) and the QA-merge-gate / level-2 / `cloud_change` consumers named in [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 are **not wired** — none has a clean runtime entry point, and gating `agent-cli plan` is a second breaking CLI change that also breaks the ADO-webhook fan-out; recorded as a follow-up unit. `feature-build`'s conditional `ux_intent` / `test_plan` admission (per the dossier's ratified set, ADR 0100) is also deferred — the native path carries no ratified-set context. See [status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) 2026-09-06 B1 + B2 entries.

---

## Start here

- **What this delivers, in one sentence:** every consuming agent refuses to run without a valid, signed
  input packet — the same check, at the point both the headless `agent-cli` path and the plugin's
  native-skill path pass through — so the gate that is offered today becomes the boundary we sell.
- **The bug this closes, named exactly:** `cmd_plan` opens a real PM gate on every successful plan
  (`create_feature_spec_build_approval`, `agent_core/cli/plan_build.py:222`) and
  `_approve_feature_spec_build_approval` (`agent_monitoring/api/_helpers.py:2426`) resumes the build on
  approval — but `cmd_build` (`agent_core/cli/plan_build.py:241`) performs **no admission check at all**.
  `agent-cli build --task-file X` bypasses the gate entirely. The machinery is right; the boundary is not
  enforced.
- **Read before writing anything:** [ADR 0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
  in full; this spec's **Review Notes**; the task file for the step you are on; and the last two entries
  of [status/agent-context.md](../../../../status/agent-context.md).
- **Three task files, grouped into two sessions** ([CLAUDE.md §2](../../../../../CLAUDE.md) permits a
  spec to group its task files, and this spec does):

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | none | One shared validation function, then its call sites. `02` adds callers to exactly what `01` defines — splitting them ships a check with one consumer and no evidence it generalizes |
  | **B2** | `03` | none | The plugin path is a different execution surface, and step 1 may move a seam. It gets its own session for that reason alone |

  **The group is the session unit — do not take more than the group.** `tasks/01`'s Evaluation
  Criteria are verified **in full** before `tasks/02` starts — in particular the six refusal modes,
  including the hosted-app-unreachable one. A B1 that reaches `02` with `01`'s criteria unchecked has
  already failed, whatever the suite says.

  **Nothing is dropped by grouping.** Every Step and **every** Evaluation Criterion is executed exactly
  as written, and a grouped session writes **one** dated implementation-log entry naming both task
  files ([ADR 0066](../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
- **No migration in this spec, at all.** If a task reaches for `alembic revision`, stop and report it —
  everything this spec needs was created by D10.
- **Test baseline:** record `uv run pytest` before the first edit, and inherit D10's close-out count
  rather than this spec's — say so before starting if yours differs.
- **Out of scope, named so a task does not drift into it:** creating, signing, uploading or reviewing
  packets (all **D10**); the decision verbs and RICE (**D12**); any change to what makes a feature yellow;
  enforcement in the hosted API (the hosted app never executes —
  [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) — so it is
  not in the path and cannot refuse); a scheduler or poller.

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-shared-admission-check-and-cmd-build.md) — the shared check, `--packet-id` on `cmd_build`, fail-closed, and the diagnostic refusal | none |
| [`02`](tasks/02-the-remaining-consuming-agents-and-doctor.md) — the same check on every other consuming agent, plus `agent-cli doctor`'s reachability probe | none |
| [`03`](tasks/03-the-plugin-path-shares-the-boundary.md) — the plugin / native-skill path reaches the check through the same code, and cannot bypass it | none |

---

## Verified Decisions

All closed 2026-09-06. **A task file states these; it never re-opens one.**

| # | Decision |
|---|---|
| **VD1** | A consuming agent takes an **explicit `--packet-id`** and validates it. Not a lookup by convention, not resolution from ambient dossier state, and **not** "id if given, else resolve" — one lookup path. |
| **VD2** | The check **fails closed**. Missing, unsigned, wrong type, wrong org, wrong addressee, or the hosted app unreachable ⇒ exit non-zero, do nothing. |
| **VD3** | **There is no `--no-packet-check` flag and no offline override.** An escape hatch on a correctness boundary becomes the CI default, and a boundary with a documented bypass is not sellable. The cost — a hosted outage stops gated builds, and gated agents cannot run offline — is stated and accepted; if it proves untenable the answer is a superseding ADR, not a flag. |
| **VD4** | This is deliberately **not** [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s fail-open spool, and the distinction is principled: **reporting what happened may fail open** (a lost report costs a row in run history); **deciding whether to act may not** (a bypassed gate costs the boundary). The precedent followed is [ADR 0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)'s fail-closed path. |
| **VD5** | The check lives **at the entry point both execution paths share** — one implementation, neither path able to bypass it. Guarding `agent-cli` alone and recording the plugin path as a named gap was considered and rejected: the plugin is the surface customers use interactively. |
| **VD6** | **A refusal is a diagnosis.** It names the required packet type, the persona who owes it, that persona's assignment, and the three ways through: sign it, upload it, or declare it `absent` — which is a legitimate resolution yielding a **yellow** feature, never a blocked one. |

---

## Review Notes

**Read these now, not at review time.**

1. **Fail-closed must include the unreachable case, and that is the one that gets missed.** An
   implementation that refuses on "no packet" but proceeds on `ConnectionError` has taken the cheap
   branch and will pass a naive test suite. Assert the unreachable case explicitly, with the HTTP client
   stubbed to raise.
2. **`absent` is not a bypass and must not behave like one.** A packet declared `absent` by a human is a
   *valid, signed* packet — the agent proceeds and the feature reads yellow. A packet that is simply
   missing is a refusal. If those two collapse into one branch, the boundary is gone. Assert they are
   distinct.
3. **Never refuse on yellow.** Yellow blocks nothing
   ([ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
   [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
   §4). The check refuses on a *missing or invalid packet*, never on the yellow computation. A test that
   makes a feature yellow and asserts the agent still runs is mandatory.
4. **One implementation, not two that agree.** The tempting shortcut is a copy of the check in the
   plugin path. Assert by `grep` that there is exactly one function performing the validation and that
   both paths call it.
5. **`cmd_build --packet-id` is a breaking change to a public CLI surface.** It must be recorded in
   `map/06-public-surfaces.md` and in `docs/status/plugin-packaging.md`, not slipped in.
6. **The refusal message is a criterion, not polish.** A fail-closed boundary is only tolerable if it
   always says how to get through it. A refusal that prints "packet required" and exits fails VD6.
7. **Do not enforce in the hosted API.** The hosted app never executes
   ([ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)), so it
   is not in the path of a locally invoked agent. A server-side check would be enforcement theatre.
