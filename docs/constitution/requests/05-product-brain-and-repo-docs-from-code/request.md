# Request 05 — Repo docs from the code, and a product brain the code backs

**State:** `open` — only the owner flips this to accepted
**Opened:** 2026-09-30 · **Stream:** `agent-context` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"lets keep product brain and repo docs separate even though both generated during product setup but
both are separate i think product brain had most of the things the docs need a serious intervention"
(statement #2); "we do need Ai to read but use code base to verify things from code" (statement #6);
and "when a feature is complete from digest update only the required information both in repo docs
and product brain" (statement #13).

## Scenario — the done condition

> I connect a repo and open its repo docs and see what each part of the code does, each line linked
> to the file it came from. When the brain is drafted, anything the code doesn't back is flagged
> before I sign. And when a feature closes, only what it changed is updated in both.

(decider drafted; owner agreed 2026-09-30, statement #17)

**Shown on:** app.vyomgrid.com after deploy, on personalAgent (statement #17)
**Walk:** admin; the EventSink §12 re-check; one closed request (statement #17)

It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/84](../../specs/phase-b/84-repo-docs-from-the-code/spec-plan.md) — unit **U41**, repo docs from the code ([ADRs 0231](../../../decisions/0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md)–[0233](../../../decisions/0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md)) | "open its repo docs and see what each part of the code does, each line linked" | built 2026-09-30 (sessions A–C; see the spec's Status line) |
| [phase-b/85](../../specs/phase-b/85-the-brain-checked-against-the-code/spec-plan.md) — unit **U42**, the brain checked against the code ([ADR 0234](../../../decisions/0234-a-brain-claim-about-the-code-is-checked-against-the-repo-docs-before-sign-off-and-signed-sections-are-re-checked-once.md), amended by [ADR 0236](../../../decisions/0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md)) | "anything the code doesn't back is flagged before I sign"; the EventSink re-check | built 2026-09-30 (sessions A–C, uncommitted, not deployed; see the spec's Status line) |
| [phase-b/86](../../specs/phase-b/86-a-shipped-feature-updates-only-what-it-changed/spec-plan.md) — units **U43** + **D19**, a shipped feature updates only what it changed ([ADR 0235](../../../decisions/0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md), [ADR 0237](../../../decisions/0237-a-close-proposal-waits-on-its-sign-off-card-section-09-lists-both-kinds-of-record-and-its-contradictions-use-the-claim-check.md)) | "when a feature closes, only what it changed is updated in both"; the Walk's "one closed request" | decisions closed 2026-09-30 (VD1–VD17); ready to schedule, session A first |
| [phase-b/91](../../specs/phase-b/91-understanding-reads-every-ticked-folder/spec-plan.md) — unit **U48**, understanding reads every ticked folder ([ADR 0244](../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md)) | "see what each part of the code does" for every ticked folder and docs folder; "anything the code doesn't back is flagged" without false flags (the 2026-10-01 personalAgent run, #70) | decisions closed 2026-10-02 (#70–#89 ✓); ready to schedule, session A first |

A spec is linked only if it names the part of the scenario it moves. Each linked spec-plan carries
`**Request:** [05-product-brain-and-repo-docs-from-code](../../../requests/05-product-brain-and-repo-docs-from-code/request.md)` under its Status line.

**Not yet covered:** nothing. A7 (docs going stale on push) is out of scope for this request (statements #20–#21): U43 updates both after each shipped request, and a manual Re-read covers anything pushed outside a request.

## Checks and corrections

Demo rows by the build session, correction rows by correction mode ([kinds](../README.md#correct)).

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
