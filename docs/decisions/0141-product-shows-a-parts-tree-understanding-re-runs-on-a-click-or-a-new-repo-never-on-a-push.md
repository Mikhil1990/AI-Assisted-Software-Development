# 0141. Product shows a parts tree; understanding re-runs on a click or a new repo, never on a push

**Status:** Accepted — §3 amended by [ADR 0233](0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md) §4 (the click re-reads repos whose repo docs are out of date first); §1 amended by [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) (2026-10-02: labels decide which folders are read in full; the whole repo is still read) **Changed 2026-10-18 (owner review):** §1's "labels never change what is read" no longer holds: [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) reads every ticked folder and skips unticked ones.
**Date:** 2026-09-15
**Amends:** [ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) /
unit R3 (what a push re-runs), [phase-d/28](../constitution/specs/phase-d/28-product-scoped-baseline-derivation/spec-plan.md)
VD2 as extended by [ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §2
(derivation at the end of every `cmd_onboard_repo`)
**Builds on:** [ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
(`block_realizations` carries repo↔part), the 2026-09-15 `scan_root` decision (whole repo always read),
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (the hosted app never reads code itself)
**Companion ADRs:** [0139](0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md),
[0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md).

## Context

A product is sometimes one repo that holds the frontend, backend and database, and sometimes several
repos with one job each. Today the Product page asks for a typed list of repository URLs with one
role per whole repo (ADR 0095). That cannot say "`web/` in this repo is the frontend". The user wants
a **tree the user can look at and correct**, flexible to both shapes.

Separately, every GitHub push enqueues an `onboard-repo` re-index (R3). Since G4, that command ends
by re-deriving the product description. So every push can re-run the costly step. The user wants the
costly understanding to run only when it is asked for, or for a newly added repo.

## Decision

### 1. The parts tree is labels, not a reading filter

Product shows **one tree: product → each connected repo → its folders**. The AI **pre-labels**
the tree from each repo's read, marking a whole repo or a folder as `backend｜frontend｜database｜other`.
A person **confirms or changes** labels. Labels are stored as the v3 `parts` fact (ADR 0140 §1);
changing one is answering that fact. **Labels never change what is read.** The whole repo is always
read, as decided for `scan_root`.

The folder list comes from the read, not from the hosted app: onboarding reports the repo's folders
(top two levels, at most 200 entries, ignoring hidden, vendored and build-output folders) in the
repo's `onboarding_state`. A repo not yet read shows as a leaf with "not read yet".

### 2. A push refreshes the cheap read only

A push-triggered re-index (`reindex-push` → `onboard-repo` with the webhook trigger) **re-reads the
code map and nothing else**: no interview, no questions, no product derivation. Impact checks on PRs
stay current. Product shows **"Code changed since we last understood your product"** when any
repo's last read is newer than the last understanding run.

### 3. Understanding runs on three occasions only

- **The first read of each repo** runs that repo's per-repo pass (ADR 0140 §2).
- **When the last declared repo is read** (ADR 0139 §4), the cross-repo pass and the product
  derivation run once.
- **An admin clicks "Re-run understanding"** on Product. It re-runs the cross-repo pass and the
  derivation over what is already read, without re-reading any repo.

**Adding a repo later reads only that repo**, runs its per-repo pass, then a *fits-the-product* pass
(ADR 0140 §2). The derivation runs again after that pass, and no other repo is re-read.

A manual **Re-read** of one repo in Settings (ADR 0139 §1) refreshes that repo's read. Its
questions and parts are regenerated only if the admin also clicks Re-run understanding. That
extra click is the cost gate.

## Rejected

- *Tree ticks that skip folders from reading*: this reverses the `scan_root` decision taken the
  same day, and needs indexer-side scoping that rivals ADR 0067's two-orgs answer for shared monorepos.
- *A tree from the GitHub API before connecting*: GitHub only, needs new App calls, and does not
  work for other providers or local mode. The first read is cheap and works everywhere.
- *Keep re-deriving on every push*: this is the cost the user objected to. Derivation's
  unchanged-input skip still spends the interview and still re-reads every input.
- *No refresh on push at all*: PR impact checks would run against old code.
- *Re-read every repo when one is added*: this re-pays for knowledge already confirmed.

## Consequences

- No migration of its own. Folders live in the existing `onboarding_state` JSON and parts in profile
  answers. "Last understanding run" is a `last_understood_at` column on `product_profiles`, added by
  the same migration as ADR 0140's `product_questions` table and set at the end of every pass.
- `cmd_onboard_repo` must know its trigger: first read, manual re-read, webhook, or new repo. The
  end-of-command derivation moves behind that check, and a new `agent-cli understand-product` command
  backs the Re-run button. That is a surface change, so `map/05` and `map/03` get rows.
- The *Parts of your product* block list and the raw `block_key` rows on Product are replaced by the
  tree. Seams keep their read-only list until a later change.

## Amendment (2026-09-18) — the label set widens from four to eight

§1's four roles (`backend｜frontend｜database｜other`) become eight:
`backend｜frontend｜database｜deploy｜docs｜tests｜config｜other`. Prompted by the owner noticing a
`deploy/` folder had no real identity beyond "other" in the architecture roster; researched against
`part-label-vocabulary-brief.md` before deciding.

Each label still maps to a `kind` written on the roster block it produces (`_ROLE_TO_KIND`, same
mechanism ADR 0159 established) — only the mapping table grows:

| label | kind |
|---|---|
| `deploy` | `infra` |
| `docs` | `docs` |
| `tests` | `test` |
| `config` | `config` |

All labels remain uniform: ticking a connected part always writes one `product_block` +
`block_realization` row (ADR 0159's rule is unchanged) and always sorts its folder into doc-priority
tier 0 (ADR 0161's `selection_order` is unchanged, and was already label-agnostic — this amendment
does not touch it). No "doc-priority only, skip the roster write" carve-out is introduced.
`PRODUCT_BLOCK_KINDS` (the SPA's manual block-edit enum, `agent_monitoring/api/_helpers.py`) gains the
four new `kind` values so roster-imported blocks with the new kinds stay editable through the SPA's
own edit route. No migration: `product_blocks.kind` is free-text with no DB-level enum. Implementation
is [phase-b/41](../constitution/specs/phase-b/41-repos-in-settings-ai-led-understanding-on-product/spec-plan.md)
tasks/06.
