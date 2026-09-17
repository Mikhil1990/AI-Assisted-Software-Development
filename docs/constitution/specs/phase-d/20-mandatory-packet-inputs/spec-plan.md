# Spec Plan: Mandatory packet inputs — the admission check that makes the boundary real

**Unit:** D11 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-06 · unit D11 · stream `agent-context` · pytest **653 passed, 12 skipped** (unchanged across all three task files; no new tests, K7). Three task files across two sessions (B1: `01`+`02` — 2026-09-06; B2: `03` — 2026-09-06), no migration. [ADR 0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md); VD1-VD6 in the spec. One shared **fail-closed** check — `agent_core/packet_admission.py::require_admitted_packet` (exactly one validation function) — reached from **both** doors: `agent-cli build` calls it inline, and the `claude_plugin` `feature-planning` / `feature-build` skills call it via the new deterministic `agent-cli admit-packet` command. Byte-identical four-part refusal from either door; no skip / force / offline flag anywhere. **Partial by deliberate decision (option A, B2):** headless `agent-cli plan` (`feature_intent`) and the QA-merge-gate / level-2 / `cloud_change` consumers named in [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 are **not wired** — none has a clean runtime entry point, and gating `agent-cli plan` is a second breaking CLI change that also breaks the ADO-webhook fan-out; recorded as a follow-up unit. `feature-build`'s conditional `ux_intent` / `test_plan` admission (per the dossier's ratified set, ADR 0100) is also deferred — the native path carries no ratified-set context. See [status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) 2026-09-06 B1 + B2 entries.

---

## Start here

This spec adds a mandatory admission check that requires every consuming agent to receive a valid, signed packet before it can run. The check is implemented once at the shared entry point used by both the head‑less `agent‑cli` command and the plugin’s native‑skill path, preventing any bypass. It fixes the bug where `cmd_build` previously skipped the gate entirely, making the boundary enforceable and sellable. The check fails closed with no escape flag, and refusals provide a diagnostic explaining how to satisfy the requirement.

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | none | One shared validation function, then its call sites. `02` adds callers to exactly what `01` defines — splitting them ships a check with one consumer and no evidence it generalizes |
  | **B2** | `03` | none | The plugin path is a different execution surface, and step 1 may move a seam. It gets its own session for that reason alone |
| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-shared-admission-check-and-cmd-build.md) — the shared check, `--packet-id` on `cmd_build`, fail-closed, and the diagnostic refusal | none |
| [`02`](tasks/02-the-remaining-consuming-agents-and-doctor.md) — the same check on every other consuming agent, plus `agent-cli doctor`'s reachability probe | none |
| [`03`](tasks/03-the-plugin-path-shares-the-boundary.md) — the plugin / native-skill path reaches the check through the same code, and cannot bypass it | none |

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

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
