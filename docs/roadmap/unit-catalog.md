# The Unit Catalog

**Written 2026-08-28. Supersedes the eight-phase plan as the thing a session reads to pick up work
— [ADR 0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md).**

**Reconciled 2026-08-29** against the phase-b / phase-d implementation logs: **P1, P2, P6, S1, S2
built and verified**; **D1** (`phase-d/10`) is **complete** — all three task files built and verified
2026-08-29 (`145 passed`); **P5** `tasks/03` is under active development in a separate
session.

This is a **catalog, not a pipeline.** There is no order. Tracks (`R`/`P`/`S`/`D`/`A`/`X`) are
navigational labels and carry no sequencing meaning. Any unit outside a declared chain may be taken
first — which is the point, because [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
as amended says: **sign an org, then build what that org needs.** A real customer requirement outranks
anything written here.

**[specs/README.md](../constitution/specs/README.md) remains the authority on what is built.** This file
says what is *left*, and who owns it.

---

## The separability test

Every unit answers all four, in writing, below. A unit that fails (4) is split here and the split is named.

1. **Startable** — without any other unqueued unit finishing first.
2. **Verifiable** — its own done-condition, as a **named command and its expected output**, never a description.
3. **Abandonable** — half-built, the system still works.
4. **Sized** — one session, or a short chain of sessions.

## How to use this file

- A session takes a unit, schedules it as a spec under `docs/constitution/specs/`, and builds it through
  Mode A / Mode B exactly as [CLAUDE.md §2](../../CLAUDE.md) describes. **The catalog changes what gets
  picked up, not how it is executed.**
- Each unit names its **stream** ([CLAUDE.md §10](../../CLAUDE.md)) — that is the ledger the session
  appends to.
- Each unit names the **specs it inherits**. Specs are never renumbered; see [§ Spec mapping](#spec-mapping).

## The four declared chains

Twenty-three of twenty-eight units are startable cold. These five, across four chains, are not — stated
plainly rather than disguised:

| Chain | Why the dependency is real |
|---|---|
| **S1 → S3 → S6** | Slot assignment needs an admin role to assign *from*; the coverage fallback needs a slot to be uncovered |
| ~~**D1 → D4**~~ (D1 built 2026-08-29) | A release sign-off signs *a section at a version*; without the section entity there is nothing to sign |
| **D1 + D2 → D3** | Propagation walks correspondence edges from a ratified section; both ends must exist |
| **D1 → D5** | A vision section is a section |

Each chain's **first link is independently startable and independently valuable.**

---

# Track R — Runtime & reach

*The execution runtime, its distribution, and the clouds a customer runs it on.* **Stream: `deployment`.**

### R1 — Deploy packaging, all three clouds

**What.** Close the deploy packaging gap for Azure, GCP and AWS together. The three adapters exist over
one cloud-agnostic `GitHubWebhookHandler`; none can be deployed without a manual vendoring/wheel build.

**Separability.** (1) Startable — the adapters and handler are built. (2) Verifiable — below.
(3) Abandonable — packaging is additive; nothing today depends on it. (4) **Fails — split, see below.**

**Done.** `agent-cli deploy --cloud azure|gcp|aws` each emits a deployable bundle with exit 0; each
deployed endpoint returns `200` to a signed test webhook payload.

**Split (three sessions).** (a) the packaging manifest and artifact format, cloud-agnostic — leaves the
system working on its own; (b) the three adapter bundles; (c) live deploy and verification.
**Not split by cloud** — [ADR 0036](../decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)
forbids that tiering.

**Inherits.** `phase-1/07`. **Drives.** ADR 0036.

### R2 — Publish the runtime distribution

**What.** The plugin has never been published; the package is unpublished, which is also *why* R1's
build systems cannot resolve dependencies.

**Separability.** (1) Startable. (2) Verifiable. (3) Abandonable — nothing consumes the published
artifact yet. (4) One session.

**Done.** `claude plugin validate --strict` exits 0, **and** the plugin installs and runs from its
published source on a machine with no local checkout.

**Inherits.** `docs/status/plugin-packaging.md`. **Note.** [ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
is already satisfied — everything reachable through the plugin is reachable through `agent-cli`.

### R3 — Adapter/queue parity

**What.** Make all three cloud adapters enqueue rather than run inline. The GitHub PR webhook already
does ([ADR 0026](../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)); the
adapters as a set do not.

**Separability.** (1) Startable — the job queue is built. (2) Verifiable. (3) Abandonable — an adapter
still running inline is today's behaviour. (4) One session.

**Done.** POST a payload to each of the three adapters → HTTP `202`, a `queued` row in `jobs`, and no
synchronous agent run in the response path.

**Inherits.** `phase-1/07`, `phase-b/09`.

---

# Track P — Platform spine

*The hosted app: identity, surfaces, telemetry.* **Streams: `frontend-ux` / `deployment`.**

### P1 — Retire the anonymous local path

**What.** [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) says every
surface authenticates through the hosted app. The code still ships `AGENT_MONITORING_AUTH_MODE=local`
as the default. **This is a defect against a decision, not an accepted gap.**

**Separability.** (1) Startable — the revocable PAT and cookie session shipped with `phase-d/01`/`07`
([ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)). (2) Verifiable.
(3) Abandonable — half-done leaves the current permissive default in place. (4) One session.

**Done.** With no env override, `curl /api/runs` without credentials returns `401`; with a valid PAT,
`200`. `uv run pytest` passes at or above the recorded baseline. **Full scope** (2026-08-29 decision
session): P1 also owns the live cutover of `app.vyomgrid.com` — selecting and standing up the IdP,
migrating the deployment — so it ends with the live site actually authenticated, not just the code
default flipped.

**Spec:** [phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md) —
**decisions closed 2026-08-29**, `tasks/01`–`03` written, ready to schedule (Mode B). Multi-session.
New ADRs: [0042](../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md)
(degraded-mode posture) and [0043](../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)
(Auth0 is the hosted IdP).

**Inherits.** `phase-b/02`. **Stream:** `deployment`.

### P2 — Native skill runs reach run history ✅ Built 2026-08-29

**What.** The most-used execution path is the least observed — native skill runs bypass monitoring
entirely. ADR 0032 requires them to report.

**Separability.** (1) **Startable independently of P1** — the PAT machinery it needs is already built,
so this does not wait on the auth default flipping. (2) Verifiable. (3) Abandonable — unreported native
runs are today's state. (4) One session.

**Done.** Run a native skill end to end → its run id appears in `GET /api/runs` with `initiated_by`
populated.

**Spec:** [phase-b/13](../constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md) —
**decisions closed 2026-08-29** ([ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md):
new `POST /api/runs` ingest endpoint, PAT from env, fail-open local spool). `tasks/01`–`03` written,
ready to schedule (Mode B). Multi-session.
**Built 2026-08-29** — all three tasks done: `POST /api/runs` + `agent_core/hosted_client.py` +
`agent-cli report-run` + fail-open spool + "report the run" in all four native SKILL.md files (plugin
`0.5.0`). Verified end to end against a live local `agent-cli serve` with a real bearer PAT: a native
run reaches `GET /api/runs` with `deployment_model="native"` and `initiated_by` populated.

**Inherits.** `phase-b/01`, `phase-b/11` (the "native-skill runs bypass monitoring" cross-cutting gap).
Cost/token capture stays with `phase-b/11` / **P6**. **Stream:** `agent-context`.

### P3 — Fleet view ✅ BUILT

**What.** A multi-run view over the built orchestrator.

**Status.** **Built and fully verified 2026-08-26** (this catalog was stale until 2026-08-29).
`phase-d/05` decisions closed 2026-08-24 (D2 = SSE, D3 = defer mid-run feedback; no new ADR);
`tasks/01` (unified `/api/activity` feed + `unified_status` vocabulary) and `tasks/02`
(SSE `/api/activity/stream`, `Activity.tsx` replacing `Dashboard`+`RunList`, row Pause/Resume/Cancel,
persisted view state, ⌘K palette) both built 2026-08-24; the four live-browser criteria verified
2026-08-26 via bootstrapped Playwright. See
[phase-d-implementation-log.md](../status/phase-d-implementation-log.md).

**Done.** With two jobs enqueued, `/app`'s Command Center lists both with live status transitions
(`queued` → `running` → terminal) without a manual refresh. — **Met.**

**Inherits.** `phase-d/05`. **Stream:** `frontend-ux`.

### P4 — Notification digest, PR rejection write-back, preferences UI ✅ BUILT

**What.** `phase-d/08`'s second task file. Task 01 (email routed per org member, notify-and-link)
shipped first.

**Status.** **Built and verified 2026-08-24** (this catalog was stale until 2026-08-29).
`phase-d/08` `tasks/02` — digest scheduler, PR rejection write-back (ADR 0013),
notification-preferences UI — all built; spec-plan Status: "complete for v1 scope" (steps 5–6,
Slack app + signed callbacks, permanently out of scope per D1).

**Done.** Reject an approval → a comment appears on the corresponding PR; the digest job sends on its
schedule; a member's preference change suppresses the matching notification. — **Met.**

**Inherits.** `phase-d/08` `tasks/02`. **Stream:** `frontend-ux`.

### P5 — Session & organizational context memory 🟡 MACHINERY BUILT; TRIGGER PENDING (`tasks/03`, Mode B)

**What.** Phase C retrieves docs *into* a run; nothing writes back what a run learned.

**Status.** `tasks/01` + `tasks/02` **built and verified 2026-08-24** (Verified Decisions D1–D6):
the session entity, deterministic digest writer, bridge indexing into a second doc root, retrieval
into Product Understanding, the session/file-context UI, and the optional review flow. **But the
machinery had no trigger** — nothing opens a session (`open_session` is called only from tests), the
same "built infrastructure with no caller" shape that sent `phase-d/10` step 6 back to Mode A.
**Closed 2026-08-29 (unit P5 Mode A):**
[ADR 0049](../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)
— a session is bound 1:1 to a **Feature Dossier** (opens with the dossier, closes with its
go/no-go gate), and the digest is written in **two stages**: deterministic `render_digest`
synchronously at close (never blocks), then an **input-gated LLM re-draft** as an async
`write-session-digest` job (fail-open to the deterministic digest). Verified Decisions **D7–D10**;
`tasks/03` written and **under active development in a separate session as of 2026-08-29**.
`AGENT_REPO_ROOT` stays the single-repo v1 seam (D10).

**Done.** Opening a Feature Dossier opens a session bound to it; closing the dossier writes a digest
(deterministic immediately, LLM-redrafted within a job cycle when inputs changed) that a later
Product Understanding run on the same files retrieves. An unchanged re-close makes zero LLM calls.
— **Pending `tasks/03` (Mode B; in progress in a separate session as of 2026-08-29).**

**Inherits.** `phase-d/09`. **Stream:** `agent-context`.

### P6 — Cost, token & prompt-version telemetry

**What.** Deferred in Phase B; it blocks any eval work beyond fixture replay.
**BUILT 2026-08-29** ([ADR 0046](../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md));
`phase-b/11` `tasks/01`–`03`, `142 passed`. One live-model end-to-end run still owed (no credentials
in the build env; engine capture + wiring + record path each verified in isolation).

**Separability.** (1) Startable. (2) Verifiable. (3) Abandonable — null fields today.
(4) Short chain.

**Done.** `GET /api/runs/{id}` returns non-null token counts and prompt version for a run executed
after the change; non-null `cost_usd` for an **SDK-engine** run (legacy-engine `cost_usd` is null by
decision — no rate table; native runs stay null). `GET /api/stats` returns `total_cost_usd`.

**Decisions (ADR 0046).** SDK real cost+tokens; legacy tokens-only; native null + optional
`POST /api/runs` passthrough. Usage crosses the `LLMClient` seam via a `last_usage` side-channel, not a
`call()` return-type change. One `prompt_hash` per run = the primary agent's effective prompt
(override + detection-mode block + user template), hash-only. Additive nullable columns, dual-write
best-effort. Evaluation Engine + Fireworks-vs-Claude side-by-side stay out.

**Inherits.** `phase-b/11`. **Stream:** `agent-context`.

### P7 — Reconcile the multi-tenant registry

**What.** `phase-1/08` shipped a JSON store and deferred a production registry. `phase-d/01` then built
hosted `organizations`. **Nobody has said whether the JSON store is now superseded.** This unit is the
one-session decision, either way.

**Separability.** (1) Startable. (2) Verifiable. (3) Abandonable. (4) One session — likely Mode A only.

**Done.** Either the JSON store is recorded as superseded (spec status flipped, an ADR if it is a seam),
or the production registry is finished with `GET /api/orgs/{id}/repos` resolving from one store.

**Inherits.** `phase-1/08`. **Stream:** `deployment`.

---

# Track S — Stakeholder graph

*Personas, assignment, queues, roles. Forced into existence by ADRs 0035/0037/0038.*
**Stream: `stakeholder-sync`.**

### S1 — Roles & admin

**What.** `phase-b/10` has stood as "❌ Deferred — gated on a second real approver." **That gate was
passed by decision**: [ADR 0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
makes assignment an admin act, so an admin role is a prerequisite, not a future nicety.

**Separability.** (1) Startable — orgs and membership are built. (2) Verifiable. (3) Abandonable — a
single-role org is today's state. (4) Short chain.

**Done.** A non-admin org member receives `403` on an admin-only route; an admin receives `200`;
`uv run pytest` passes.

**Status.** ✅ **Built 2026-08-29** —
[ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(binary `admin｜member` on `org_members`; admin gates org-config mutations only; earliest member is
the first admin; the admin is also the first *substitute approver* — a capability recorded now, built
by S3/S6, inserted as tier 1b in ADR 0038's fallback order).
[phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md) `tasks/01`–`03` shipped
(`137 passed`): migration `0014` + `get_org_role`/`set_org_role`/`count_org_admins`, `_require_org_admin`
on the six config routes + `PUT …/members/{user_id}`, `/me` per-org `role` field, minimal SPA gating.

**Inherits.** `phase-b/10`. **First link of chain S1 → S3 → S6** — S3 must build the substitute-decider
flow + its attribution flag; S6 implements the tier-1b step.

### S2 — `assigned_to` and the per-person decision queue

**What.** [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
requires each stakeholder to hold a queue with two halves. A per-person queue cannot be rendered from
one global queue — `approval-model.md` has listed `assigned_to` as missing since it was written.

**Separability.** (1) Startable — independent of S1; assignment-by-admin (S3) is a *writer* of this
field, not a prerequisite for the field or the queue. (2) Verifiable. (3) Abandonable — the global
queue keeps working. (4) Short chain.

**Done.** `GET /api/approvals?assigned_to=me` returns only that user's rows; two signed-in users see
disjoint inboxes for the same org.

**Scoped by ADR 0040:** **dossier-scoped.**

**Inherits.** New work from ADR 0035; touches `phase-b/03`.

**Status.** ✅ **Built 2026-08-29** —
[phase-b/14](../constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md) `tasks/01`,
`140 passed`, migration `0015_approvals_assigned_to`. `assigned_to` populated only for the three
dossier persona gates (creation-time resolve from `dossiers.claims_json` + backfill on claim);
`GET /api/approvals?assigned_to=me` filters to the caller. No admin/oversight view of another
user's queue and no SPA change in this unit (deferred, not dropped).

### S3 — Persona slot assignment per feature

**What.** ADR 0037: when a feature is defined, an **admin assigns people to persona slots** from a
dropdown of org members — per feature, not as standing global roles. The human who actually decided is
recorded in the sign-off, not just the slot. **Supersedes ADR 0022's self-service claiming.**

**Separability.** (1) **Needs S1** — there is no admin to do the assigning. (2) Verifiable.
(3) Abandonable — unassigned slots behave as today. (4) Short chain.

**Done.** An admin assigns a member to a persona slot on a feature; a non-admin cannot; the resulting
sign-off record names the deciding human and the slot separately.

**Scoped by ADR 0040:** **dossier-scoped.**

**Status.** 🟡 **Decisions closed 2026-08-29** —
[ADR 0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(admin assignment reuses `dossiers.claims_json`, only the writer changes; `POST .../claim` deleted;
the tier-1b admin-substitute flow is built here, unenforced and flagged by inference; persona
eligibility on profiles and third-party delegation are deferred).
[phase-b/15](../constitution/specs/phase-b/15-persona-slot-assignment/spec-plan.md) is Mode B —
`tasks/01` (backend: `POST /api/dossiers/{id}/assignments`, `_require_assigned_or_substitute`, delete
the claim path), `tasks/02` (`Dossier.tsx` assignee `<select>` + substitute marker). No migration.

**Inherits.** New work from ADR 0037; the tier-1b step from ADR 0045 §5 (phase-b/10 VD8).

### S4 — Recommendations as a distinct record type

**What.** ADR 0037: **anyone may attach a recommendation**, which is input and never a signature — the
same line [product-vision.md §6.3](../vision/product-vision.md) draws for agent evidence, drawn for
human advice. This is the `payload`/`thread` gap `approval-model.md` names.

**Separability.** (1) Startable — independent of S1/S3; a recommendation needs no role and no
assignment. (2) Verifiable. (3) Abandonable. (4) One session.

**Done.** Any org member POSTs a recommendation to a pending decision; it renders distinctly from an
approval; attempting to satisfy the gate with it alone leaves the decision `pending`.

**Inherits.** New work from ADR 0037.

### S5 — Queue aging, colour bands, urgency with a stated reason

**What.** ADR 0035's amendment: age in days, colour-banded, and urgency **raised by another stakeholder
with a stated reason** — not a self-declared priority field. Deliberately **no LLM in this path**
([ADR 0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)); it is platform logic
in `agent_monitoring`.

**Separability.** (1) Startable — computable from `approvals` rows and timestamps that already exist;
does not need S2. (2) Verifiable. (3) Abandonable. (4) One session.

**Done.** Queue rows render age in days within the defined bands; `POST` raising urgency without a
`reason` returns `400`; the reason is persisted and displayed with the flag.

**Inherits.** New work from ADR 0035's amendment.

### S6 — Persona coverage fallback: consultant, then admin-enabled auto

**What.** [ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)'s
three tiers. **The accountability line is the whole point**: an auto-decision must always name the human
who enabled it, and auto-enabled slots must render visibly differently from individually-considered ones.

**Separability.** (1) **Needs S3** — a slot must be assignable before it can be *un*covered.
(2) Verifiable. (3) Abandonable — an uncovered slot simply blocks, as today. (4) Short chain.

**Done.** With a persona set to auto for one feature, the resulting decision record names the enabling
admin and the delegation, and the UI renders it visibly distinctly from a human-considered sign-off.

**Inherits.** New work from ADR 0038. **Last link of chain S1 → S3 → S6.**

---

# Track D — Document layer

*The baseline, its sections, their correspondence to code, and what goes stale.* **Stream: `agent-context`.**

### D1 — The baseline object and the `Section` entity

> **Decisions closed 2026-08-29** — spec [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md),
> [ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
> (per-section versioning, content-hash bump rule, section-by-section on-demand ratification, hosted
> storage as derived prose via a runtime ingest call — closing ADR 0034's three open items). Step 6
> was reopened (no agent emits arc42 prose) and closed by
> [ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
> — a thin `BaselineDeriver` helper runs an **input-gated LLM drafting pass** in the runtime, and
> `agent-cli onboard-repo` now requires LLM credentials. **`tasks/03` (`BaselineDeriver` + `input_digest`
> gate, Alembic `0017`/`0018`) and `tasks/01` (schema, store, ingest route, `agent-cli report-baseline`,
> incl. step 6a — onboarding derives sections 01/03/12) and **`tasks/02`** (dossier derivation of
> sections 11/10, the `section_ratification` gate + invariant guard, the two baseline read routes,
> the SPA "Baseline" panel) are **all built and verified 2026-08-29 (`145 passed`)** — Postgres store
> branches and live-model derivation are dialect-neutral / stub-verified only. **Unit D1 is complete.**

**What.** A stored, versioned **Product Architecture Baseline** made of `Section` rows, each carrying a
status (`observed` vs. ratified per [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md))
and a `ratified_against_version`. Derived per section from the existing product
([ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)) —
**nobody authors it**, partial is valid, and four sections (02, 04, 08, 09) have no drafting agent today.

**Deliberately one unit, not two.** A baseline object with no `Section` entity is a blob nobody can
ratify *against*; splitting them produces two units where neither alone passes test (3).

**Separability.** (1) Startable — `phase-d/06` built the dossier that amends this; the thing amended is
what is missing. (2) Verifiable. (3) Abandonable — the dossier flow works as today.
(4) Short chain.

**Done.** Onboard a repo → one versioned baseline row per derived section, every one `observed`; a write
attempting to mark a section ratified without a human signature and a `ratified_against_version` is
rejected. — **Met 2026-08-29.** Org-scoped onboarding writes input-gated rows for 01/03/12; a dossier
run derives 11/10; `upsert_baseline_section(status='ratified')` raises and `db.ratify_baseline_section`
(only reachable from the `section_ratification` approval-resolve path, which also demands the version
still match) is the sole writer of `ratified`.

**Inherits.** New work from ADRs 0034/0035; extends `phase-d/06`. **First link of three chains.**

### D2 — Correspondence edges

**What.** A **persisted section→artifact realization edge**. Phase C's bridge index is the mechanism and
is still pointed at *this repo's own docs*; `phase-d/06` joins evidence per run rather than storing an
edge. This unit is Phase C re-aimed at a customer repository, with the edge stored.

**Separability.** (1) Startable — independent of D1; the edge can be built and verified against this
repo's own docs before a baseline object exists. (2) Verifiable. (3) Abandonable — per-run joining
continues to work. (4) Short chain.

**Done.** Given a section identifier, a single query returns the code artifacts realizing it, from a
stored edge — not from a per-run recomputation; the same query returns the reverse direction.

**Inherits.** `phase-c/01`, `phase-c/02`.

### D3 — Staleness propagation

**What.** [product-vision.md §6.1](../vision/product-vision.md)'s core capability: when a section moves,
every ratification signed against the old version is marked stale and returned to its owner's queue with
the delta.

**Previously blocked on [#16](../vision/open-questions.md); now unblocked by
[ADR 0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md).**
Its scope is **compute and render only** — no cap, no expiry, no escalation, no auto-resolution. A stale
section is a legitimate steady state and acting on it is the org's call. Note that `phase-d/06`'s shipped
"staleness indicator" is a **codebase-map freshness flag**, not document staleness; this is the real one.

**Separability.** (1) **Needs D1 + D2** — propagation walks correspondence edges from a ratified section.
(2) Verifiable. (3) Abandonable. (4) Short chain.

**Done.** Amend a section that carries a ratification → the ratification's status becomes stale, it
appears in the signer's queue, and the record names the version it was signed against and the version
that now holds. Nothing expires or self-clears.

**Inherits.** New work from ADRs 0034/0035/0039.

### D4 — The after-the-code half: release sign-off

**What.** [product-vision.md §6.4](../vision/product-vision.md) — sections **07 Deployment View** and
**11 Risks**, accountable to SRE / Ops and consulted by Security / Compliance. **No phase has ever owned
this.** A release sign-off is a ratification like any other and goes stale the same way: ops signed off
against a deployment view that has since moved.

**Smaller than it looks — the drafting agents already exist.** `agent-cli infra-audit` (`phase-4/02`,
including `--live` Azure query) derives the deployment view = section 07; the compliance/architecture
audit (`phase-4/01`) derives risks = section 11. **What is missing is only the sign-off object on top.**

**Separability.** (1) **Needs D1** — a sign-off signs a section at a version. (2) Verifiable.
(3) Abandonable. (4) Short chain.

**Done.** An SRE/Ops sign-off on section 07 persists with its `ratified_against_version`; a later
amendment to section 07 returns it to that signer's queue as stale.

**Inherits.** New work from product-vision §6.4; consumes `phase-4/01` and `phase-4/02` output.

### D5 — The vision section for a greenfield product

**What.** [ADR 0040](../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md):
where there is no product to derive a baseline from, the org writes a **vision section** — the intent for
the thing that does not exist yet — and the feature dossiers are written from it. As the product gets
built the baseline grows underneath it in the normal way.

**It is not a target architecture.** ADR 0034 forbids an authored ideal the derived baseline is measured
against; a vision section describes intent *before anything exists* and is never scored against.

**Separability.** (1) **Needs D1** — a vision section is a section. (2) Verifiable. (3) Abandonable —
greenfield onboarding is not supported today either way. (4) Short chain.

**Done.** Onboard a repository with no derivable baseline → a vision section is created and a feature
dossier can be opened against it; once sections become derivable they are created as `observed`
alongside it.

**Inherits.** New work from ADR 0040. **No existing spec covers this.**

---

# Track A — Agents & intake

*Agent capabilities and what submits work.* **Stream: `agent-context`.**

### A1 — Ticketing beyond ADO

**What.** Jira and Linear intake. ADO Boards is built.
**Status: deliberately unqueued — customer-driven.** Take it when a signed org needs it (ADR 0033 amended).
**Done.** A Jira (or Linear) webhook payload produces a `queued` job with the same contract ADO produces.
**Inherits.** `phase-2/03`.

### A2 — Live incident ingestion

**What.** PagerDuty/Sentry ingestion feeding the Incident Learning agent.
**Status: deliberately unqueued — customer-driven**, as `phase-3/03` already records.
**Done.** A live alert payload produces a `queued` incident-learning job.
**Inherits.** `phase-3/03`.

### A3 — Prod UX error digest

**What.** `phase-4/03`'s scheduler — its second stated blocker — **is now built** (2026-08-25). Its first
blocker stands: it *"requires a real production app with real traffic to be worth anything."*
**Status: on hold.** Reopening restarts **Mode A at Decision 2**, not from scratch; task files are marked
stale, not rewritten. Decision 3 (surface) is effectively pre-answered by
[ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) — Activity, not Inbox.
**Done.** *Undefined pending Mode A.*
**Inherits.** `phase-3/04`.

### A4 — Automatic eval gate

**What.** The eval harness exists and does drift detection; **nothing runs it automatically**, so prompt
changes ship unverified.
**Separability.** (1) Startable — though it is far more useful after P6. (2) Verifiable. (3) Abandonable.
(4) One session.
**Done.** A deliberately regressed prompt fails CI with a non-zero exit and a named failing fixture.
**Inherits.** `phase-b/05`.

### A5 — Triage agent

**What.** The agent-shaped gap in the catalog: noticing a stalled queue and proposing what to do.
**Status: deliberately unscheduled.** Routing was answered by ADR 0037 (a human admin assigns), leaving
triage alone. All six built agents operate on **repository artifacts**; this would operate on **people
and pending decisions**. An agent that only formats a queue has no judgment to exercise — and per
[ADR 0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) it may
never resolve anything on the org's behalf.
**Inherits.** The fifth gap in [objective.md](../vision/objective.md)'s agent catalog.

---

# Track X — Proof

*Evidence the thing works, and for someone else.* **Streams: `deployment` / `stakeholder-sync`.**

### X1 — First external org connected and running

**What.** [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)'s
threshold, as a unit. **A marker, not a brake** — but it is also the only unit that changes what every
other unit is worth, because it is what makes a real requirement available to outrank this catalog.
The nearest path is converting the 2026-08-16 external tester, who predates the hosted org model.

**Separability.** (1) Startable. (2) Verifiable. (3) Abandonable. (4) Not a code session — an
onboarding one.

**Done.** An organization whose owner is not the author has a repo onboarded through the normal path, and
`GET /api/runs` scoped to that org returns runs it actually produced.

**Stream:** `stakeholder-sync`.

### X2 — One live end-to-end run, real repo and real model

**What.** The cross-cutting gap behind five specs' open rows. Distinct from X1: this is technical
validation, X1 is a customer.

**Separability.** (1) Startable — nothing blocks it. (2) Verifiable. (3) Abandonable. (4) One session.

**Done.** One agent run against a real repository with a real model, end to end, producing a PR — recorded
with its run id. **Closes the open rows in `phase-0/01`, `phase-0/06`, `phase-1/03`, `phase-2/01`,
`phase-2/02` at once.**

**Stream:** `deployment`.

---

## Spec mapping

**Every spec in [specs/README.md](../constitution/specs/README.md) maps here. Specs are never renumbered.**
Built specs are listed as history and need no unit.

| Spec | Status | Unit |
|---|---|---|
| phase-0/01–06 | ✅ Built | — (01 and 06's live-run rows close with **X2**) |
| phase-1/01–06 | ✅ Built | — (03's live-run row closes with **X2**) |
| phase-1/07 Serverless webhook adapters | ✅ Built, packaging manual | **R1**, **R3** |
| phase-1/08 Multi-tenant registry | 🟡 Partial | **P7** — *and see "homeless by decision" below* |
| phase-2/01, 02 | ✅ Built | — (live-run rows close with **X2**) |
| phase-2/03 Ticketing intake | ✅ Built (ADO only) | **A1** |
| phase-2/04 Spec approval UI | ✅ Feature-complete | — |
| phase-3/01, 02 | ✅ Built | — |
| phase-3/03 Live incident ingestion | ❌ Deferred | **A2** |
| phase-3/04 Prod UX error digest | ⏸ On hold (D1 closed 2026-08-24) | **A3** |
| phase-3/05 RCA → policy guardrail | ✅ **Built 2026-08-24** | — |
| phase-4/01, 02, 03 | ✅ Done | — (01 and 02's output is consumed by **D4**) |
| phase-b/01 Run history store | ✅ Built | **P2** (its bypass gap) |
| phase-b/02 Monitoring read API | ✅ Built, no auth | **P1** (spec [phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md), decisions closed 2026-08-29) |
| phase-b/03 Approval inbox | ✅ Built, single-operator | **S2** |
| phase-b/04 Pre-apply HITL gate | ✅ Built | — |
| phase-b/05 Eval harness | ✅ Built, nothing runs it | **A4** |
| phase-b/06 Server-rendered UI | ✅ Built, retained as rollback | — *not work* |
| phase-b/07 SPA frontend | ✅ Built | — |
| phase-b/08 Postgres/Supabase | ✅ Built | — |
| phase-b/09 Orchestrator job queue | ✅ Built | **R3** |
| phase-b/10 Governance, RBAC & escalation | ✅ Built 2026-08-29 (ADR 0045); S1 scope — role + admin-gating + `/me` role field + SPA gating | **S1** |
| phase-b/11 Cost & prompt telemetry | ✅ Built 2026-08-29 (ADR 0046); `tasks/01`–`03` | **P6**, **P2** |
| phase-c/01, 02 Bridge index & filtered context | ✅ Built | **D2** (re-aimed at a customer repo) |
| phase-c/03 Docs sync hooks | ✅ Built | — |
| phase-d/01 Accounts, orgs, repo connections | ✅ Built | — |
| phase-d/02 Agent registry | ✅ Built | — |
| phase-d/03 Actor chain & attribution | ✅ Built | — |
| phase-d/04 Workspace shell & navigation | ✅ Built | — |
| phase-d/05 Command center fleet view | ✅ Built & verified 2026-08-26 (decisions closed 2026-08-24, no new ADR) | **P3** |
| phase-d/06 Onboarding & first run | ✅ Complete | **D1**, **D5** extend it |
| phase-d/07 VS Code surface parity | ✅ Built | — |
| phase-d/08 Notification & async approval | ✅ Built & verified 2026-08-24 (v1 scope; steps 5–6 out per D1) | **P4** |
| phase-d/09 Session & org context memory | 🟡 `tasks/01`+`02` built 2026-08-24; trigger gap closed by [ADR 0049](../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) 2026-08-29 (D7–D10); `tasks/03` in progress in a separate session (Mode B) | **P5** |
| phase-d/10 Baseline object & `Section` entity | ✅ **Built 2026-08-29** — all three task files built & verified, `145 passed`. ADRs 0047 + 0048 | **D1** |

**Units with no existing spec** — new work created by decisions, not inherited: **S3**, **S4**,
**S5**, **S6** (ADRs 0035/0037/0038), **D3**, **D4**, **D5** (ADRs 0034/0035/0039/0040 and
product-vision §6.4), **R2**, **X1**, **X2**. **D1** now has a spec — `phase-d/10`
([ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)).
**S2** is built — [`phase-b/14`](../constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md),
2026-08-29.

### Homeless by decision

Stated rather than assigned a unit to look tidy:

- **`phase-1/08`'s JSON registry** is *probably* superseded by `phase-d/01`'s hosted `organizations`, and
  nobody has confirmed it. **P7** exists to make that call — it is not an assertion that the work remains.
- **The triage agent (A5)** is a named gap with no unit scheduled and no date. It is in the catalog so it
  is not rediscovered as a surprise, not because it is queued.

## Cross-cutting gaps, and which unit closes each

Replaces the gap table at the foot of `specs/README.md` with owners:

| Gap | Closed by |
|---|---|
| No dashboard authentication | **Closed** — `phase-d/01`, 2026-08-23 |
| Nothing submits to the job queue | **Closed** — ADO webhook, `SchedulerLoop`, PR webhook (ADRs 0024/0026) |
| Webhooks still run synchronously | **R3** |
| Deploy packaging is manual | **R1** |
| No live end-to-end run against a real repo + model | **X2** |
| No automatic eval gate | **A4** |
| Native-skill runs bypass monitoring | **Closed** — **P2** / phase-b/13, 2026-08-29 |
| Anonymous local auth path contradicts ADR 0032 | **P1** |
| No baseline object, no `Section` entity | **D1** |
| No persisted section→artifact edge | **D2** |
| No document staleness propagation | **D3** |
| The after-the-code half is unowned | **D4** |
| No greenfield entry point | **D5** |
| No per-person queue (`assigned_to`) | **S2** |
| No roles; slots cannot be assigned | **S1**, **S3** |
