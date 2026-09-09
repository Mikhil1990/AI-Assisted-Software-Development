# 0075. The documentation mirror holds a durable, verbatim copy of customer documentation — a named exception to ADR 0015's custody clause

**Status:** Accepted
**Date:** 2026-09-01
**Narrows (custody clause only):** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
— its execution posture (never executes against a durable clone) is **unchanged**; only its
"never holds... customer source" / "keeps customer code off our infrastructure entirely" language
(lines 26, 35) is narrowed to exclude one named class of file: prose documentation.
**Narrows:** [ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
§6 — "holding the profile is not holding customer source" reasons from "documents *we* author"; a
verbatim mirror is not authored by us, so §6's argument does not extend to it and this ADR is the one
that decides whether holding it is acceptable.
**Builds on:** [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(the per-section content-hash-versioned table shape — reused for the row grain, **not** for
ratification), [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
(one clone path, credential adapters, local-first default, hosted-clone sandboxing — cited, not
re-decided), [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
(PAT-authenticated ingest + fail-open spool — reused verbatim for transport),
[knowledge-placement.md](../vision/knowledge-placement.md) (the "three piles" framing this ADR adds a
fourth pile to).
**Scopes:** unit **D7** in [roadmap/unit-catalog.md](../roadmap/unit-catalog.md); spec
[phase-d/15](../constitution/specs/phase-d/15-documentation-mirror/spec-plan.md).

## Context

Today, onboarding a repo (`agent_core/agents/onboarding.py::RepoOnboarder.materialize` →
`_build_docs_bridge`) clones the repo, walks its documentation directories
(`docs_bridge.DEFAULT_DOC_ROOTS = ("constitution", "incidents", "docs")`, plus whatever else a
generic customer layout puts at the root — `README`, `CONTRIBUTING`, a top-level `docs/`) to build
an ephemeral docs↔code bridge index, and then **deletes the clone**, taking the bridge DB and every
byte of documentation text with it (`RepoOnboarder.run`'s `finally: shutil.rmtree(clone_dir, ...)`).
Nothing durable remembers what a repo's documentation said. Every agent run that would benefit from
it — Product Understanding drafting baseline sections, a stakeholder asking "what does our runbook
say about this," a future dossier citing the customer's own onboarding guide — either re-clones and
re-reads, or does without. This is the gap [unit-catalog.md](../roadmap/unit-catalog.md) names under
"Cross-cutting gaps still open": *"Customer documentation is read during a run and then thrown away
with the clone."*

**Why the existing custody story does not already cover this.** Two ADRs speak to what the hosted
app is allowed to hold, and neither authorizes a durable documentation copy as written:

- [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) line 26: *"[the hosted app]
  never holds a long-lived at-rest copy of customer source."* Line 35: the default posture *"keeps
  customer code off our infrastructure entirely."* Read plainly, a customer's `docs/` tree is part of
  "customer source" — it lives in the same git repository, under the same clone, subject to the same
  trust story ADR 0015 built (customer-hosted cache by default, ephemeral, evicted after a run).
  Nothing in ADR 0015 distinguishes a `.py` file from a `.md` file.
- [ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
  §6 says *"the product profile and the documents we author from it are hosted, durable, and ours to
  hold. This does not reopen ADR 0015... holding **product documents we author** is a different
  object from holding their codebase."* That argument's load-bearing word is *author*: the profile
  and the arc42 baseline (ADR 0047) are text an **agent produced**, not a copy of anything the
  customer wrote. A verbatim mirror is the opposite case — every byte is customer-authored — so §6's
  reasoning does not reach it, and quoting §6 to justify D7 would be citing an argument for a
  different claim.

Both of those readings are accurate as written, and both stop short of D7's request: a **durable,
at-rest, verbatim copy of a customer's own documentation files.** Building D7 without deciding this
first would leave two ADRs each telling a security reviewer something the code no longer does. This
ADR is that decision, made explicitly rather than discovered later as a contradiction.

**Where this sits relative to [knowledge-placement.md](../vision/knowledge-placement.md)'s "three
piles."** That vision file names *our process* (hosted, never customer-visible), *product docs*
(hosted, agent-**authored**, one object per product), and *repo docs* (a **thin file we write** into
their repo, git-native). None of the three is "their own pre-existing documentation, copied
verbatim." This ADR names a fourth pile and is explicit that it is not the same object as either
hosted pile knowledge-placement.md already describes:

| Pile | Authored by | Held where | This ADR |
|---|---|---|---|
| Product docs (ADR 0047 baseline, D6 profile) | **us** (agent-drafted, human-ratified) | hosted, durable | unaffected — governed by ADR 0047/0071 |
| Repo docs (the thin per-repo file) | **us** | git-native (their repo) | unaffected |
| **Documentation mirror (this ADR)** | **the customer** | hosted, durable, **verbatim, unratified** | new |
| Customer source (code) | the customer | never durably held (ADR 0015 cache model) | unaffected |

The mirror is explicitly **input**, not our IP: it is what the customer already wrote, copied, not a
knowledge product we generated. It sits *beneath* the product docs pile as one of the things a
drafting agent may read from — the same relationship the input-gated `BaselineDeriver` (ADR 0048)
already has to `README`/`product-rules.md`, just persisted instead of re-read from a fresh clone
every time.

## Decision

### 1. What is stored

The **verbatim, byte-for-byte text** of a repo's documentation files — the same class of file
`docs_bridge` already reads and discards: files under recognized documentation roots
(`docs_bridge.DEFAULT_DOC_ROOTS` plus a generic top-level `README`/`CONTRIBUTING`/`CHANGELOG`) that
are prose/markdown, not code. **No summarization, no LLM pass, no derivation** — this is a mirror,
not a drafting input transformed into something else. Selecting the exact discovery rule (which
extensions, which root names beyond the three this repo's own bridge uses, a size ceiling per file)
is the spec's job; the boundary this ADR fixes is the *kind* of file — documentation the customer
wrote, never their source code, build artifacts, or secrets-bearing config.

### 2. Where it is stored: its own table, not `baseline_sections`

A new table, **`doc_mirror_files`**, both DB backends, reusing D1's row shape
([ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)):
content-hash-versioned, one row per (repo connection, file path), tenant-scoped.

It is deliberately **not** `baseline_sections`, because that table carries three things that do not
apply to a verbatim customer file:

- **An accountable persona and a ratification gate** (ADR 0035/0047 §5) — ratification means a named
  human vouches that agent-derived text is true. A mirrored file is not a claim anyone derived; there
  is nothing to vouch for beyond "this is what their repo said," which the content hash already
  proves. Adding a ratification gate here would ask an admin to sign off on their own README.
- **The ratified-write guard** (phase-d/10 `tasks/02`, governed by ADR 0047 §5's ratification model)
  — the rule that a `baseline_sections` row past ratification cannot be silently overwritten by a
  re-derivation without going through the staleness path (unit D3). A mirror row has no ratified
  state to protect; a re-onboard simply **replaces** the stored text for that path, wholesale, the
  same "replaced per non-no-op re-derivation, not versioned as history" idiom unit D2's
  `section_correspondence_edges` already uses (ADR 0047's sibling migration `0024`).
- **Coupling to arc42.** `baseline_sections.arc42_section` ties a row to one of the twelve sections a
  built agent drafts. A mirror file has no arc42 section — it is filed by **path**, not by which
  section it might inform.

`doc_mirror_files` columns: `id`, `tenant_id`, `repo_connection_id`, `file_path`, `version`,
`content_hash`, `text`, `produced_by`, `created_at`, `updated_at`; `UNIQUE(repo_connection_id,
file_path)`; indexes on `tenant_id` and `repo_connection_id`. No `status`, no
`ratified_against_version`, no `ratified_by/at` — those columns exist on `baseline_sections`
precisely because ratification exists there; omitting them here is the concrete expression of "this
table carries none of that."

### 3. Retention: one current copy per file, not a history

Like `baseline_sections`'s upsert, a version bump **overwrites `text` in place** — the table holds
the current mirror, not an archive of every past revision. A file whose content is unchanged since
last onboarding causes no write (content-hash match, ADR 0047 §2's rule, reused verbatim). A file
**removed** from the customer's repo since the last onboard is removed from the mirror in the same
pass — the ingest reports the complete current file set for that connection and the store reconciles
to it (upsert paths present, delete rows for paths no longer reported), so the mirror never
accumulates documentation for files the customer has since deleted. Durability is bounded to "what
they currently have," not "everything they ever had."

### 4. Deletion on disconnect

`DELETE /api/orgs/{org_id}/repos/{repo_id}` (`db.delete_repo_connection`) **must** delete every
`doc_mirror_files` row for that `repo_connection_id` in the same transaction. This is a **new**
requirement this table imposes on the delete path — it does not retroactively fix
`baseline_sections`' pre-existing gap (that table is not cascade-deleted today, and closing it is out
of this ADR's scope), but the durable-copy promise this ADR makes is conditional on deletion actually
working, so `doc_mirror_files` does not ship without it. `tasks/01` in the spec must implement and
verify this cascade as an Evaluation Criterion, not defer it.

### 5. Transport: the existing scoped-PAT ingest path, unchanged

No new clone path and no new credential mechanism. Discovery happens inside the **already-existing**
`RepoOnboarder.materialize` span — the same clone (or local checkout, or sandboxed hosted clone)
[ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
already produces, read before that clone is deleted, exactly where `_build_docs_bridge` already
reads the same files today. The mirror step is a **new sibling of `derive_baseline`** in
`RepoOnboarder._finish` (or a step inside `materialize`, for the sandboxed hosted path — the spec
decides which, both already exist as call sites) — it does not open a second onboarding sequence.

Reporting the discovered text to the hosted store reuses [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s
shape exactly, the way `agent-cli report-baseline` already does for `baseline_sections`: a new
`agent-cli report-docs-mirror` (or a `type` field on the existing spooled-report flusher — the
spec's implementation choice) → `hosted_client.py::post_docs_mirror_files` → `POST
/api/docs-mirror/files`, PAT-authenticated the same dependency `POST /api/runs` and `POST
/api/baseline/sections` use, fail-open-spooled to `~/.agent-platform/spool/` on a network or auth
failure so onboarding still completes. No org's admin ever hands us a new credential for this; the
credential that already reaches the clone (ADR 0070 §2) is the only one involved, and it is never
itself transmitted or stored — only the text it unlocked.

### 6. This is not disclosed to the customer at connect time — a deliberate, named override

**Decision, made 2026-09-01:** the onboarding flow, the connection UI, and any consent or
"what happens when you connect a repo" copy **do not currently state** that documentation content is
persisted server-side. The customer-facing story continues to say a repo is "connected" and
"indexed"; it does not say "your documentation is copied to our database and kept until you
disconnect."

This is named here as a decision, not left implicit, because it is the one place this ADR
deliberately widens a gap between the public trust story and the true custody posture:

- **The tradeoff.** ADR 0015's marketed default — "keeps customer code off our infrastructure
  entirely" — is now true for source and false for documentation, and nothing in the product tells an
  admin that split exists. Disclosing it precisely (which is the honest choice) costs onboarding
  friction and a harder trust conversation before **X1** (first external org connected and running)
  — exactly the kind of admission a not-yet-proven product has the least room to absorb. Not
  disclosing it costs nothing today and creates a real liability if a customer later discovers the
  gap between what they were told and what is actually retained: it reads as broken trust, not a
  reasonable technical nuance, however this ADR frames it internally.
  **This ADR accepts the second cost as smaller than the first, for now.**
- **This is not a claim that the omission is fine forever.** It is an accepted risk with a named
  revisit trigger: **before X1** ("one org other than the author, connected and running" — ADR 0033)
  actually closes, onboarding's consent/connection copy must be updated to disclose the mirror in
  plain language, or this ADR's Decision 6 must be re-affirmed in writing with the tradeoff still
  judged acceptable at that scale. Shipping D7 to a second real customer without ever having revisited
  this line is the failure mode this paragraph exists to prevent. `docs/status/direction-wedge.md`
  should carry a dated line when X1 scheduling begins, pointing back here.
- **What is not affected.** This override covers *disclosure*, not *access control* — `doc_mirror_files`
  is tenant-scoped exactly like every other table this repo's multi-tenancy model touches (ADR 0067),
  and nothing here relaxes who can read a tenant's own mirror rows.

## Rejected alternatives

- **Store a derived summary instead of verbatim text.** Would fold cleanly under ADR 0071 §6's
  "documents we author," avoiding the custody question raised here entirely. Rejected: a summary
  loses exactly the property a mirror exists for — being able to quote the customer's own runbook
  verbatim later, rather than a paraphrase that may drift from what they actually wrote. If summarized
  knowledge is wanted later, that is a **different** object built on top of the mirror, not a
  replacement for it.
- **Extend `baseline_sections` with a `source = 'mirror'` row kind instead of a new table.** Smaller
  migration, but forces every reader of `baseline_sections` to branch on whether ratification,
  `arc42_section`, and the write guard apply — exactly the shape ADR 0047 §*Rejected alternatives*
  already rejected once ("a dedicated table" won over overloading an existing one) for a structurally
  identical reason. Rejected for the same logic, one level down.
- **Keep full version history per file.** Gives an audit trail of what a customer's docs said over
  time, but doubles the at-rest liability this ADR is already accepting a cost for, for a capability
  nothing built today consumes. Reachable later (the table is additive) if a real reader needs it.
- **Disclose the mirror at connect time now, as part of this same session.** The more honest default,
  and the one this ADR's Decision 6 explicitly flags as owed before X1. Rejected for *this* session
  specifically because the task that opened D7 scoped it as a custody/schema decision, not a
  copy-and-consent-flow change, and bundling an onboarding-UX rewrite into the ADR that admits the gap
  risks the UX slipping and the disclosure never actually landing. Tracked as the Decision 6 revisit
  trigger instead of silently deferred.
- **Require explicit customer opt-in before mirroring anything (mirror is opt-out, matching the
  hosted-clone opt-in shape ADR 0070 §4 already uses for execution).** Consistent with this repo's
  existing "hosted-side custody is opt-in" pattern. Rejected for v1 on the same reasoning as Decision
  6's tradeoff — an opt-in gate is itself a disclosure, and the same onboarding-friction argument that
  deferred disclosure defers this. Revisit together with Decision 6.

## Consequences

- **ADR 0015's custody clause is narrowed, not reversed.** Its execution posture (the hosted app
  never executes against a durable clone; the cache is per-run and evicted) is **fully intact** and
  this ADR changes nothing about source code. Only the specific sentences "never holds a long-lived
  at-rest copy of customer source" and "keeps customer code off our infrastructure entirely" no longer
  describe documentation files — they remain exactly true for everything else in a customer's repo.
  A forward-pointer note is added to ADR 0015 pointing here (append-only, per this repo's ADR
  convention — ADR 0015's own text is not edited).
- **ADR 0071 §6 is narrowed, not contradicted.** §6's claim ("documents we author... is a different
  object from holding their codebase") continues to hold for the baseline and the product profile.
  It simply does not, and was never claimed to, cover a verbatim mirror — this ADR is the one that
  authorizes that separate object, on its own reasoning. A forward-pointer note is added to ADR 0071.
- **A new unit, D7**, with its own spec ([phase-d/15](../constitution/specs/phase-d/15-documentation-mirror/spec-plan.md)),
  written against this ADR.
- **`doc_mirror_files` is a new table** (both backends), additive, no backfill, next free Alembic
  revision after `0027`.
- **A new `agent-cli report-docs-mirror` path and `POST /api/docs-mirror/files` ingest endpoint** are
  `K1`/`K3` events this ADR is the record for.
- **Nothing yet reads the mirror.** Unit-catalog's separability test (4/4: startable, verifiable,
  abandonable, sized) holds precisely because nothing downstream depends on it existing — Product
  Understanding, the `BaselineDeriver`, and any future stakeholder-facing "what do our docs say"
  surface are candidate readers, wiring any of them in is explicitly **out of scope** for D7 and a
  later unit's decision, the same boundary ADR 0071 §*Consequences* drew around D6 and arc42 drafting.
- **Disclosure debt is now tracked, not silent** (Decision 6). The unit-catalog / direction-wedge
  entry for D7 should link here so "was this ever meant to be disclosed" has one answer.

## Out of scope

**The product ontology.** [ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
VD3 already settled that the ontology covers the **full product knowledge model** — repositories,
infrastructure, pipelines, environments, cloud accounts, ticketing, observability, personas, business
context — and that it is an authored schema, not a documentation-section checklist. This ADR does not
touch, narrow, or extend that scope. The mirror is a *source* an ontology-driven interview or a
drafting agent could later read from; it is not itself part of the ontology, and D7 introduces no new
ontology fields. arc42's per-repo, per-feature section structure remains the separate, correct home
for "which documentation topics exist" — this ADR does not reopen that boundary either.

## Amendment (2026-09-08) — "nothing yet reads the mirror" is retired by ADR 0096

[ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
(unit D9, built) made the mirror the **subtraction set** of the hosted repo profile and reads it at
materialization time — the mirror has its first real consumer. The custody decision (durable verbatim
copy, no ratification, cascade-delete on disconnect) stands.
