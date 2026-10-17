# 0183. Every request carries a short, system-written heading with its kind as the prefix

**Status:** Accepted
**Date:** 2026-09-21
**Unit:** gap **G12** ([unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `frontend-ux`
**Scopes:** spec [phase-b/55](../constitution/specs/phase-b/55-a-request-carries-a-short-heading-and-sessions-becomes-the-live-view/spec-plan.md)
**Builds on:** [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
(the request and its kind label), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the LLM call runs in the runtime job, never the API route), [ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
§2 (the `open-dossier` default path is clone-free; VD6's `load_config` pattern for a worker-side pass),
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3 (best-effort,
fail-open, never blocks), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surface, never enforce), [ADR 0182](0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
§3 (the fail-open surfacing shape this reuses: a failure is recorded, rendered and swallows nothing),
[ADR 0181](0181-the-profile-is-per-user-first-last-and-job-title-derive-the-display-name-and-email-stays-the-stored-record.md)
(people are shown by name), [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) (reasoning
models can spend the whole budget and return empty — the heading pass is bounded and its failure is a
first-class state).

## Context

A work request is stored as its own text — `dossiers.request_text`, plus `work_kind` and
`requested_by` (ADR 0104 §3). Nobody can find that text again: the request page is reachable only by
the redirect right after submission or a hidden benchmark panel, the Inbox card for a pending
level-1 decision showed no request text until the uncommitted sketch, and the Sessions list renders a
server-chosen title of `pr_url` or `"Dossier <first-8-chars-of-id>"`
(`agent_monitoring/api/_app.py:4374`) — meaningless to a person scanning a list.

The product owner decided (2026-09-21, this session): every request gets a **short heading — "a few
words" — written by an LLM, prefixed with its kind** ("Feature: …", "Incident: …"), so that every
surface that names a request can name it in words a person wrote and would recognise. The heading is
a signpost, not a document: the requester's own text stays the record, always one click below the
heading.

Facts this builds on (verified 2026-09-21): `dossiers` has no title column (latest migration
`0061_user_profile_names`; the one migration this needs becomes `0062`). The `open-dossier` job
(`agent_core/cli/dossier.py::cmd_open_dossier`) already runs clone-free on the default path (ADR 0176
§2), already opens with the request text in its run report (ADR 0182 §3), and already records a
fail-open persona-suggestion failure in three places. The nine kinds and their display labels are one
shared list (`WORK_KINDS`, `components/RaiseRequestModal.tsx:26–38`) reused by the level-1 panel's
kind-correction select.

## Decision

### 1. The kind prefix is the request's own kind — always

The heading is `<Kind>: <a few words>`, where `<Kind>` is the request's stored `work_kind` rendered
through the one shared `WORK_KINDS` label list: **Feature, Enhancement, Bug, Incident, Security,
Tech debt, Hotfix, Compliance, Other.** The prefix is a deterministic string joined to the LLM's few
words — the LLM never writes the prefix.

**The kind always wins; a PR never overrides it.** A PR-linked request keeps its kind prefix ("Bug:
Fix checkout timeout"); the PR link is shown on the card and the request page, not in the heading.
(Decided by the product owner 2026-09-21: "in request we select label that always wins.") If the
request's kind is later corrected at the level-1 gate, the prefix follows the corrected kind —
re-derived from stored data, never a stored duplicate of it.

### 2. Written by the `open-dossier` job; the request lands instantly with a fallback

The heading is generated **in the `open-dossier` runtime job**, never in the API route (ADR 0015).
Submission stores the **fallback heading** — the deterministic string `Kind: <first ~8 words of
request_text>` — synchronously at the intake route, so the request appears in every list
instantaneously and never without a readable name. When the job's LLM pass finishes, it replaces the
fallback on the still-open request. The pass is **clone-free** (ADR 0176 §2) and resolves its config
the worker-side way (`load_config(Path.cwd(), agent=<key>)`, per ADR 0176 VD6 and the
`product_import.py:783/921/939` precedent). The prompt is bounded (ADR 0122: a small budget; the
heading is a few words — target **≤ 8 words / 60 characters** after the prefix), and the LLM output
is trimmed to that bound before storage.

### 3. Fail-open, surfaced, never blocking, never edited

An LLM failure never blocks and never delays anything (ADR 0100 §3, ADR 0039, ADR 0182 §3's shape):
the request keeps its fallback heading, the failure is **recorded** (a named note on the stored
payload / run report, rendered where the surfaces show the heading's provenance) — a reader can tell
"the heading pass failed" from "no heading was asked for". The heading is **system-written only**:
no person edits it and there is no regenerate button (decided 2026-09-21). The requester's text
directly below the heading is the editable record; if the heading ever needs editing, that is a
future ADR. The heading follows the language of the request text — it is a summary of what the
requester wrote, for the people who read that request.

### 4. Legacy requests keep the fallback — no backfill

Requests created before this change get **no LLM heading, ever**; their fallback heading (computed
from stored `work_kind` + `request_text` at render/store time) is permanent. This is ADR 0182's
"no backfill, one click at a time" shape applied to titles: there is no batch of LLM calls for
requests that may never be looked at again, no fix-up script, and no second migration. The fallback
is not a second-class display — it is the same deterministic string, and for many requests it will
read exactly as well.

## Rejected alternatives

- **A "PR: …" prefix for PR-linked requests** (the original sketch of the idea). Rejected by the
  product owner: the kind selected in the request always wins. A PR is an attachment, not a kind.
- **Generating the heading in the intake route.** Rejected: it puts an LLM call on the synchronous
  request path (ADR 0015), and a slow or failed model call would delay or degrade submission — the
  exact coupling ADR 0182 §1 rejected for the gate open.
- **Editable / regenerable headings.** Rejected for now: the heading is a signpost; editing it
  forks it from the requester's text and adds a permission question (who may edit) for no observed
  need. Revisit by ADR if a real consumer appears.
- **Backfilling legacy requests with LLM headings.** Rejected: cost and complexity for rows that
  may never be read again; the fallback is already honest.
- **Storing the run report text so surfaces can reuse it.** Rejected (decided 2026-09-21, this
  session's Activity question): a derived "what this run was for" line built from already-stored
  data is enough, and a second migration would break CLAUDE.md §2's one-migration rule for the
  build that carries `0062`.

## Consequences

- **One migration:** `dossiers.title` (Text, nullable — null until first stored), both backends,
  `batch_alter_table` as in `0061`. The fallback heading is written at intake; the LLM heading is a
  narrow store write from the job onto the still-open dossier.
- **Every surface that names a request names it the same way:** Inbox cards, Sessions rows,
  Product → Features entries, the request page's own heading, and Activity's request links (the
  latter two decided in [ADR 0184](0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md)).
- **The Sessions title regression dies at the root:** `title = pr_url or "Dossier <8 chars>"`
  (`_app.py:4374`) is replaced by the request's heading — the session row keeps its 1:1 dossier
  binding (ADR 0049) and its list rendering is re-faced there.
- **The heading pass is the `open-dossier` job's second LLM-free-boundary-adjacent pass** (the
  first is the persona suggestion): both best-effort, both fail-open, both recorded when they fail.
- **Docs reconcile set moves with the build** (spec phase-b/55's task files): `map/05`'s dossier and
  sessions rows, `map/03`'s intake flow row, `docs/product/approval-model.md` where requests are
  named. This ADR decides; those rows describe today's code until the code changes.
