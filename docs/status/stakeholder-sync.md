# Stream ledger: stakeholder sync

One of the four session streams ([CLAUDE.md §10](../../CLAUDE.md)). Dated ledger —
append, never rewrite.

**Scope:** keeping the people around this project aligned — the solo operator, the
external tester (GCP + Supabase), any future collaborators. Status summaries written
for a non-implementer audience, demo scripts, decision digests, what to tell whom
before a release. Docs-lane by nature.

**Related:**
- Who approves what → [docs/product/hitl-decision-model.md](../product/hitl-decision-model.md)
- Current direction, in prose → [direction-wedge.md](direction-wedge.md)
- The external tester context → [direction-wedge.md](direction-wedge.md) (2026-08-16 entry)

## Entries

### Stream opened (2026-08-27)
Created alongside the §10 session model. No open items yet — see
[backlog.md](backlog.md).

### Vision review — sync audit and doc reconciliation (2026-08-27)

**Stream:** stakeholder-sync. **Lane:** docs (`/product-change`). No code touched, no
`index_repository`.

**What was asked:** verify the vision docs still tell one story after the 2026-08-27 two-halves
reframe; audit answered and unanswered questions; check whether the phase plan covers the MVP the
vision implies; produce a redundancy/cut list.

**What was found.** The headline: **a slice of the document-graph thesis shipped on 2026-08-24**
(phase-d/06's Feature Dossier + five blocking persona gates, [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md))
**and nine documents still described it as unbuilt and unscheduled**, including the roadmap's explicit
"none is being added". Full write-up in [direction-wedge.md](direction-wedge.md) (2026-08-27 entry).

Against the MVP the vision implies — a Dossier as a delta on a stored baseline, ≥1 blocking review
edge, ≥1 realization edge, ≥1 staleness propagation event, covering both halves — **two of six
elements exist**: the dossier and the blocking review edges. Missing: the baseline object, staleness
propagation, a persisted realization edge, and the entire after-code half. The realization edge is
partial (Phase C's mechanism exists, pointed at this repo's own docs; phase-d/06 joins evidence per run
rather than storing an edge).

**Edits made this session** (13, all docs): `roadmap/implementation-plan.md` document-layer note
rewritten; `vision/product-vision.md` §6.4 + a §7 risk + §9 carve-out; `vision/spec-ontology.md`
corrected in four places; `product/personas.md` and `product/hitl-decision-model.md` reconciled to
ADR 0022; `architecture/09` ADR index extended to 0029 with refreshed groupings and "decisions still
owed"; `docs/README.md` and `architecture/01` (vision entry point, stream ledgers, superseded
`dashboard-spec.md` links, the wedge's stopping point); `CLAUDE.md` §2.4/§6/§8; `phase-d/06`
spec-plan rows 5 and 7; `vision/phase-0-bootstrapping.md` → `roadmap/phase-0-bootstrapping-flows.md`
(5 inbound links fixed); `vision/item-list.md` marked fully superseded; `not-built.md` table reset with
the old table frozen beneath it.

**Decisions made:** none. Everything above is a factual reconciliation of docs to shipped state. No
ADR was written and no alternative was closed.

**What needs the user — carried forward, not lost:**

1. Is the Feature Dossier the product's **primary work object**, or an onboarding fixture? (→ ADR)
2. Where is **Phase D's cut line**? (#20 — its own revisit condition, "once D1 is built", has passed)
3. **Blocking-edge budget and deadlock rule** (#16, and `approval-model.md` Q4/Q5 — #16 requires the
   same answer to both). Now concrete: the shipped first-run flow chains five blocking gates in series,
   which [journeys.md](../product/journeys.md) already calls the assumption most likely to invalidate
   the design, and it has never been timed.
4. Does the **after-the-code half** get a scheduled home, or an explicit written deferral?
5. Cheap closers: #10 (standalone dashboard vs Phase B), #11 (Architect persona), #14 (dossier as
   delta — answered in practice by the build, not on the record), #15 (Security/Compliance + SRE/Ops).
6. **Reopen #8** (the undefined "wedge has proven itself" threshold) — it was the stated gate on all
   document-layer work and a slice shipped past it without firing.

A second pass on *previously answered* questions was deferred by the user to a later session.

### Two decisions recorded: dossier gating vs. shell rendering, and hosted-app primacy (2026-08-27)

Follow-on to the vision review above. The user answered two of the carried-forward items; the rest
still stand open.

1. **[ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) amended.**
   "Every user in an org sees the same shell" governs **navigation and content**; ADR 0022's
   persona-gated dossier ratification governs **who may act**. Same screen, same data, different
   affordances — the same asymmetry the existing patch-approval gate already had. Neither reverses the
   other and neither reopens R3.
2. **[ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) written
   — the hosted web app is the product; the plugin/CLI is its execution runtime and in-editor reach,**
   offered to an organization as team tooling. Supersedes ADR 0016 on primacy; ADR 0016's engineering
   consequences survive. Full reasoning and knock-on effects in
   [direction-wedge.md](direction-wedge.md) (2026-08-27 entry).

**Docs reconciled to ADR 0030:** `architecture/02` (the Local-first constraint row is now a *capability*
constraint), `architecture/05` (plugin's role), `architecture/07` (§Today retitled — a hosted app over a
local runtime), `architecture/09` (0030 indexed, 0016 marked superseded on primacy, groupings and
"decisions still owed" updated), `vision/open-questions.md` #18 (re-answered) and #1 (narrowed, plus the
team-licence packaging candidate), `vision/product-vision.md` §9, `docs/README.md`, `CLAUDE.md` §8.

**Recorded as explicitly undecided**, so nobody reads them as settled: whether the no-login local path is
retained / org-gated / retired; and whether an org team plugin bundled with a Claude team licence is the
packaging — that depends on licence terms this project has not verified.

**Still open from the review, unchanged:** is the Feature Dossier the primary work object · the
blocking-edge budget and deadlock rule (#16 = approval-model Q4/Q5) · does the after-code half get a
scheduled home · cheap closers #10/#11/#14/#15 · reopening #8. **Phase sequencing was explicitly
deferred by the user to a separate session** (#20 is not answered here).

The user was also asked what input is needed to define #8's "wedge has proven itself" threshold: one
evidence type (usage / users / outcomes / revenue), one number, and what it unlocks. Not yet answered.

### Org connection as the unit, and hosted-only authentication (2026-08-27)

Third batch of the day. The user decided two more things and asked for the broken-link cleanup.

- **[ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)** —
  the **organization connection** is the unit of the product; the org team plugin is decided packaging;
  a bundled Claude licence is additional and optional, never the mechanism. Rationale in the user's own
  framing: multiple coding tools exist, they are *means* rather than the solution, so the product must
  not attach to one. Makes multi-tool plugin parity a live requirement rather than an aspiration.
- **[ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)** — every surface
  authenticates through the hosted web app, native skills included, and every run reports to the hosted
  backend. Closes [open question #9](../vision/open-questions.md) (invisible native runs) and fully
  supersedes ADR 0016. **Flagged loudly in the ADR and the ledger: the code does not match this yet**,
  and two of its follow-ups are open questions, not mechanical work — what a development checkout runs
  once `local` mode is retired, and what a plugin does offline.
- **[ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)** amendment from
  the previous batch stands.
- **17 broken doc links fixed** across phase-4 / phase-d / phase-2 spec and task files (off-by-one
  relative paths, all pre-existing) plus one wrong task filename in phase-d/07. The 18th was the ADR
  template's intentional `NNNN-slug.md` placeholder, left alone. Zero broken links remain in `docs/`.

**Docs reconciled:** `architecture/02` (two new constraint rows — no surface tied to one coding tool;
authentication is hosted-only), `architecture/09` (0031/0032 indexed, 0016 marked fully superseded,
distribution grouping rewritten as one arc, "decisions still owed" refreshed with the dev-checkout and
offline questions), `vision/open-questions.md` #1/#9/#18, `vision/product-vision.md` §9, `docs/README.md`,
`CLAUDE.md` §8, `status/direction-wedge.md`.

**Still open, carried to the next session:** phase re-arrangement (explicitly deferred by the user) ·
#8's "proven itself" threshold (the user asked for a plain-language explanation first, given this
session) · whether the Feature Dossier is the primary work object (same) · the blocking-edge budget
(#16 = approval-model Q4/Q5) · whether the after-code half gets a scheduled home · cheap closers
#10/#11/#14/#15 · pricing and tiers for an org connection.

### Threshold defined, baseline semantics corrected (2026-08-27)

Fourth batch. The user closed the tree's oldest open question and corrected a framing error this
session's own review had introduced.

- **[ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)** —
  "proven itself" = **one org other than the author, connected and running**. Closes
  [#8](../vision/open-questions.md) (open since 2026-08-12, twice reaffirmed as undefined). Same unit as
  the sale, per ADR 0031. Not met today. Overriding the gate now requires its own ADR.
- **[ADR 0034](../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)** — a
  baseline is **derived current state maintained by agents**, never an authored ideal. Two entry modes
  (existing product → derive from what's there; greenfield → start from the accompanying documentation and
  grow). **This corrects my own earlier review wording**, which described the missing baseline in a way
  that implied a hand-authored arc42 set was a precondition. It is not, and framing it that way would have
  made the product unadoptable. The build gap is unchanged and real — the object must exist, be versioned,
  and be maintained — but it is agent work, not a documentation project.

**New open questions filed:** [#21](../vision/open-questions.md) — when and by whom is a derived baseline
ratified? Load-bearing: staleness is defined relative to a human signature, so an unratified,
continuously-re-derived baseline means **nothing can ever go stale** and the vision's core capability has
no anchor. Must be answered before any staleness work. [#22](../vision/open-questions.md) — is the Feature
Dossier the primary work object or an onboarding fixture (raised in the review, still undecided).

**Docs reconciled:** `vision/spec-ontology.md` § Structures (entry modes + the ratification warning),
`vision/open-questions.md` (#8 closed, #21/#22 added), `architecture/09` (0033/0034 indexed, groupings and
"decisions still owed" updated), `CLAUDE.md` §8, `status/direction-wedge.md`.

**Carried to the next session:** phase re-arrangement (the user's stated next topic) · #21 and #22 · the
blocking-edge budget (#16 = approval-model Q4/Q5) · whether the after-code half gets a scheduled home ·
cheap closers #10/#11/#14/#15 · pricing and tiers · and the ADR 0032 code gap (hosted-only auth, native
run reporting), which needs a code-lane session on a local machine.

### Ratification anchored, threshold demoted, three clouds; phase re-cut queued (2026-08-27)

Fifth and final batch of the day.

- **[ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)** —
  only human decisions ratify; agent output is `observed` and can never be stale; each stakeholder holds
  a to-decide/decided queue and stays with a feature until it closes. Closes
  [#21](../vision/open-questions.md). Makes `assigned_to`, `ratified_against_version`, and the
  observed/ratified distinction **required work**, and escalates [#16](../vision/open-questions.md)
  (blocking-edge budget) to the highest-priority open question — a lifecycle-long queue that only fills
  is worse than none.
- **[ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
  amended** — the threshold is a marker, not a brake. Sign an org, build what it needs; a real
  requirement outranks the counter.
- **[ADR 0036](../decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)** — Azure,
  GCP and AWS all first-class; deploy packaging closes for all three together, not one at a time.
  Distinct from where we host (Azure, unchanged).
- **Phase re-cut queued** as the next session, with a full brief in [backlog.md](backlog.md) — goal is
  maximum separability so units run standalone or in a queue, with a stated four-part separability test
  and the decided constraints listed so none get re-opened.

**Docs reconciled:** `architecture/09` (0035/0036 indexed, 0033 row amended, document-layer grouping
rewritten, "decisions still owed" now leads with #16), `vision/open-questions.md` (#21 closed, #16
escalated), `CLAUDE.md` §8, `status/direction-wedge.md`, `status/backlog.md`.

**Day's total: 9 ADRs written or amended** (0018 amended; 0030–0036 new; 0033 amended), 17 broken links
fixed, and the vision→plan chain reconciled. **Nothing committed** — the user commits.

### Queue display amendment; no new agent (2026-08-27)

Closing item. [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
amended: queue shows age in days with colour bands, and urgency can be raised by another stakeholder with
a stated reason.

Asked which agent should run it. **Answer: mostly none.** The display logic is deterministic
(ADR 0006 forbids routing it through a model), and raising urgency is a human write. The genuinely
agent-shaped part — routing decisions to personas, and triaging a stalled queue — fits **none** of the six
built agents, which all operate on repository artifacts rather than on people and pending decisions.
Recorded as a fifth named gap in [objective.md](../vision/objective.md)'s catalog rather than created now.

**Session ends here at the user's call.** Next session: the phase re-cut, briefed in
[backlog.md](backlog.md).

### Assignment, recommendation, and coverage fallback (2026-08-27)

Reopened briefly after the intended stop, to record two more decisions.

- **[ADR 0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)** — admin
  assigns persona slots per feature from org members; display open to all; anyone may recommend; one
  person decides; the decider is recorded in the sign-off. **Supersedes ADR 0022's self-service claiming
  and root decision R3 generally — RBAC / phase-b/10 is now required work**, which the phase re-cut
  session must schedule.
- **[ADR 0038](../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)** —
  uncovered slot → **paid consultant** (our org, billed to the customer) → **admin-enabled auto** with a
  SOTA-model recommendation. The admin's up-front delegation is the ratifying human act, so ADR 0035 and
  product-vision §6.3 both still hold. **Second revenue line** added to [#1](../vision/open-questions.md).

**Flagged, not resolved:** who the consultants are, how they are qualified, and how much context they must
see — that last point pushes against [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)'s
per-run cache and deserves its own decision before the service is sold.

**Docs reconciled:** `architecture/09`, `vision/open-questions.md` (#1 and #16), `vision/objective.md`
(gap list narrowed to triage only), `decisions/0035` (routing correction), `CLAUDE.md` §8,
`status/direction-wedge.md`.

**Day's total: 11 ADRs written or amended.** Next session: the phase re-cut ([backlog.md](backlog.md)),
which must now also schedule RBAC.

### Unit S1 (Roles & admin) — decisions closed (2026-08-29)

Mode A session. Closed every decision for unit **S1**, wrote
[ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
rewrote [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md) (deferred →
Mode B, `tasks/01`–`03`, S1 scope only).

**What a non-implementer needs to know:**

- The product is getting its **first real role**: org members are now either **admin** or plain
  **member**. Admins manage the org's configuration (inviting people, connecting repositories,
  renaming the org); everyone else can see everything but not change those settings.
- **Every existing org's admin is whoever created it.** Nothing to do — the migration sets it.
- Admins also become the **first fallback approver**: when a decision is assigned to someone who
  isn't available, the admin can step in — recorded clearly as a stand-in, not as the assigned
  person. That flow is built later (units S3/S6); S1 just writes the rule down.
- This is the **gate that unblocks the stakeholder graph** — per-feature persona assignment (S3)
  needs an admin to do the assigning.
- Deliberately *not* in this unit: routing rules, SLA timers, an escalation router, Teams/email
  notifications, a supervision console. Those keep their trigger and are separate units (S2–S6).

**Docs reconciled:** `decisions/0045` (new), `decisions/0038` (pointer line — tier order amended),
`constitution/specs/phase-b/10-*` (spec + 3 task files), `constitution/specs/README.md` (row 10),
`roadmap/unit-catalog.md` (S1 + spec-mapping row), `status/direction-wedge.md`, this ledger.

**Next session for S1:** Mode B, `phase-b/10/tasks/01` — the `role` column, the `0014` migration +
backfill, and the `get_org_role` / `_require_org_admin` helpers. No route enforcement yet.

### Unit S1 task 01 — role column, migration, helpers (built 2026-08-29)

Mode B. `org_members` now has a binary `role` column (`admin｜member`, `NOT NULL DEFAULT 'member'`,
DB `CHECK`), added by Alembic revision `0014`. The migration backfills the **earliest-joined member
of each org to `admin`**; `create_org` and the personal-org path now write the creator as `admin`.
Two new helpers exist but **nothing enforces them yet**: `db.get_org_role` and
`api._require_org_admin` (keeps the 404-vs-403 split). Route gating + the member-role PUT + minimal
SPA hiding are tasks 02–03.

- Tests: 126 → **132 passed** (6 new helper tests; K7 — user chose helpers-only, so the migration
  is verified by a throwaway `alembic upgrade/downgrade` script, not a committed test).
- **SQLite migration is a hand-rolled table recreate** — Alembic 1.19 `batch_alter_table` would not
  carry the just-added column into the CHECK-recreate DDL. Postgres path is the plain
  `add_column` + `create_check_constraint`; not run here (no local Postgres).
- Full detail + eval-criteria signals: `status/phase-b-implementation-log.md` 2026-08-29 entry.

**Docs reconciled:** `constitution/product/map/04-data-contracts.md` (`org_members.role`),
`status/phase-b-implementation-log.md`, this ledger.

**Next session for S1:** `phase-b/10/tasks/02` — enforce `_require_org_admin` on the six
config-mutation routes, add `PUT /api/orgs/{id}/members/{user_id}` with the last-admin `409` guard
(`db.set_org_role` / `db.count_org_admins`, both backends), and `role` on the members list. Record
baseline 132 passed.

### Unit S1 task 02 — admin enforced on org-config routes (built 2026-08-29)

`phase-b/10/tasks/02` is done. The org `admin` role now **does something**: a non-admin member gets
`403` on the six org-configuration mutations — inviting people, renaming the org, and connecting /
removing / onboarding / re-indexing a repo. An admin gets `200`. Everything else — every read, and
resolving or rejecting an approval — stays open to any member (that boundary is unit S3's to decide,
not this one's).

New endpoint `PUT /api/orgs/{id}/members/{user_id}` lets an admin promote or demote a member. The
**last admin is protected**: demoting the only admin returns `409`, so an org can't lock itself out.
An admin may step down once a second admin exists.

- Tests: 132 → **136 passed** (4 new boundary tests with real PATs; K7 — user chose "core boundary
  only").
- Route method note: `api_update_org` is `PATCH /api/orgs/{id}` in code (the spec prose says `PUT`);
  method left unchanged, only the auth guard swapped.
- Postgres path not run here (no local Postgres); mirrors the existing dual-backend style.
- Full detail + eval-criteria signals: `status/phase-b-implementation-log.md` 2026-08-29 task-02 entry.

**Docs reconciled:** `constitution/product/map/05-surface-map.md` (admin boundary + the new route),
`constitution/product/map/04-data-contracts.md` (member-row `role` + PUT contract),
`architecture/05-building-block-view.md` (`_require_org_admin` in the `api.py` whitebox),
`status/phase-b-implementation-log.md`, this ledger.

**Next session for S1:** `phase-b/10/tasks/03` — `/me` gains the caller's `role`, the SPA hides the
admin-only controls for a non-admin, then flip the spec Status line and the `specs/README.md` /
`unit-catalog.md` / `CLAUDE.md §8` rows. Record baseline 136 passed.

### Unit S1 task 03 — `/me` role field + SPA gating (built 2026-08-29) · **UNIT S1 COMPLETE**

`phase-b/10/tasks/03` is done, and with it the whole spec (all three tasks). `GET /api/me` — and the
org-switcher's response — now tell the SPA the caller's role **in the org they're currently looking
at** (admin of one org, plain member of another: the field flips when you switch). The `orgs[]` list
each carries its own role too.

The dashboard now hides what a non-admin can't use: the "Invite a teammate" form, the connect /
disconnect / onboard / re-index repo controls, and the org-rename field. A member still sees the
members list and the repo list, read-only, and can still open a Dossier. This is cosmetic polish —
the real lock is server-side (task 02); a member who somehow reached the endpoint still gets `403`.
No promote/demote UI was added — that's unit S3's call (VD5).

- Tests: 136 → **137 passed** (one new test: same user is admin in org A / member in org B, assert
  `/me` role reflects the current org). Frontend `tsc --noEmit` + `npm run build` both clean.
- The cookie switch-org response is covered by construction (shared `_me_payload`), not by an
  integration test — no switch-org test harness exists. Noted in the implementation log.
- Full detail + eval-criteria signals: `status/phase-b-implementation-log.md` 2026-08-29 task-03 entry.

**Docs reconciled:** `constitution/product/map/05-surface-map.md`,
`constitution/product/map/04-data-contracts.md`, `architecture/05-building-block-view.md`,
`constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md` (Status → built; all Success Criteria
ticked), `constitution/specs/README.md` row 10, `roadmap/unit-catalog.md` (S1 section + track-S
table), `CLAUDE.md §8`, `status/phase-b-implementation-log.md`, this ledger.

**Where S1's chain goes next:** S3 (per-feature persona-slot assignment) needs a Mode A decision
session; S2 (`assigned_to` + per-person decision queue) is independently startable now.
