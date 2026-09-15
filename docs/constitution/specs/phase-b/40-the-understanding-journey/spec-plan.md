# Spec Plan: The understanding journey — four stages on Product, and an entry point for every missing review

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U2 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `frontend-ux`
**Depends on:** U1 ([phase-b/39](../39-product-location-and-minimal-repo-row/spec-plan.md), built
2026-09-15) — the Product location this lands on. [phase-b/38](../38-connect-repo-ux-and-docs-reconcile/spec-plan.md)
/ X1 must keep working unchanged (Review Note 3).
**Governing ADR:** [0134](../../../../decisions/0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md)
(**read in full before any task**). Also binding: [0129](../../../../decisions/0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md)
(Product is the location), [0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [0034](../../../../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
(baseline = derived current state), [0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(staleness surfaced, never enforced), [0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(admin gates configuration; first substitute), [0077](../../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md),
[0092](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md),
[0096](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
(project notes unreviewed), [0082](../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
and phase-b/32 / R14 (visual precedent).

**Status:** `built` · 2026-09-15 · unit U2 · built 2026-09-15 (sessions A + B + C, all six task files) ·
`npm run build`/`tsc --noEmit` exit 0 in every session; `uv run pytest` and `npx vitest run` counts
owed by the user (not run in-session, by instruction) · stream `frontend-ux` ·
[ADR 0134](../../../../decisions/0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md), VD1–VD12 · six task files in three named sessions, one migration (session A).

---

## Why this spec exists

After U1, Product shows what the platform has learned — and still no way to finish it. phase-b/39's
[§ Evidence map](../39-product-location-and-minimal-repo-row/spec-plan.md#evidence-map--what-onboarding-creates-today-and-where-it-surfaces-2026-09-14)
is the starting point and is **not restated here**. The rows this spec relies on were re-verified on
2026-09-15, graph first:

| Evidence-map claim | Re-verified signal (2026-09-15) |
|---|---|
| Profile: no screen to answer | `POST /api/profile/answers` (`_app.py:2973`) → `_helpers.ingest_profile_answer`; any `require_org_identity`; no role check, including the six fields whose answer is written through to `org_runtime_config` in that function (v2 also marks one field `repo_connections`; `ingest_profile_answer` writes nothing through for it). A person's answer is `produced_by: "interview"` (`onboarding_interview.py:224-229`); `auto` answers skipped by completeness (`loader.py:288-292`) |
| Architecture: nothing opens a sign-off for a derived section | `POST /api/baseline/sections/{id}/ratification` (`_app.py:2455`) exists; `persona` must equal `SECTION_ACCOUNTABLE_PERSONA` (`_helpers.py:1437`: 01/03 `product_manager`, 12 `domain_expert`); `assigned_to` resolved only for `sre_ops`. `ALLOWED_ORG_PERSONAS` = `sre_ops` only (`personas.py:115`). SPA client `openSectionRatification` already in `api.ts` |
| Import conflicts: no screen | `POST /api/products/{id}/import` (`_app.py:2770`), `require_org_csrf_header`, no admin check; `resolutions: {block_key: {action: keep_existing｜take_proposed｜merge｜new_block, target_block_key?}}` (`_helpers.py:688`); synchronous |
| Blocks/seams only inside a feature | `GET /api/products/{id}/blocks`, `…/seams`, `…/seams/{id}/consumers` exist |
| v1 → v2 | v2 = v1 + `repositories` (record_list, **required**); `primary_language`/`build_command`/`test_command` required → optional. No upgrade code. `profile_ratification` records `target_versions` per field |
| (diagnostic) failed job invisible | `enqueue_reindex_job` (`_helpers.py:2507`) creates the job, writes no `onboarding_state`; `orchestrator.py:313` `complete_job(…failed…)` writes only `jobs` |
| (diagnostic) Branch "—" | `default_branch` set only from `POST /api/orgs/{org_id}/repos` body; onboarding `repo_reachable` (`onboarding.py:300-310`) records no branch; local reports reach `POST …/onboarding-state` (`_app.py:2024`) |

---

## Verified Decisions

Product-shape decisions are ADR 0134; the rows below are its implementation shape. None is a fork.

**VD1 — Four stages, product-wide.** `Connected → Scanned → Drafted → Confirmed by your team`
(ADR 0134 §1). Stage state is **derived in the SPA** from existing reads; the only server change for
state is VD2. Derivation, exactly:

| Stage | Done when | In progress / failed shown when |
|---|---|---|
| Connected | ≥ 1 repo connection whose install is not pending (phase-b/38's existing install-state rule in `ReposSection.tsx`) | a connection exists but its install is not finished |
| Scanned | ≥ 1 connection's `GET …/onboarding` `status == "succeeded"` | any connection `queued` / `running` (live) or `failed` (with its error) |
| Drafted | `GET /api/products/{id}/baseline` returns ≥ 1 row | — |
| Confirmed by your team | completeness `missing_required` empty **and** for every category that has a `profile_ratification` approval, its most recent one is `approved` (none `pending`) **and** every baseline row is `ratified` | — |

A stage is shown done only when every earlier stage is done. A `ratified` row with
`has_stale_ratification` keeps Confirmed and adds a **"needs re-signing"** badge (0039).

**VD2 — A queued or failed-before-first-step onboarding is written at the source.** In
`enqueue_reindex_job`, when a hosted job is created **or reused**, the connection's `onboarding_state`
becomes `{"status": "queued", "job_id": <id>, "steps": <existing steps>}`. When the job runner finishes an
`onboard-repo` job with `status="failed"` (`orchestrator.py` — both `complete_job` failure sites) and the
connection's state is still `queued` for that `job_id`, it writes `{"status": "failed", "job_id", "error":
<the job's error, redacted with the existing git redaction>, "steps": {}}`. `GET …/onboarding` is
unchanged in shape; `"queued"` is a new `status` value. The checklist polls while `queued` as it does
while `running`. No new API field.

**VD3 — `default_branch` is recorded by onboarding.** The `repo_reachable` step detail gains
`default_branch` (the clone's or checkout's `HEAD` branch name; absent if detached). Both writers of
`onboarding_state` — the hosted direct-DB path (`cli/onboard.py:309`) and `POST …/onboarding-state` —
call one new store function `set_repo_connection_default_branch_if_empty` (SQLite + Postgres, S5) when the
detail carries it. An already-set branch is never overwritten.

**VD4 — Next action per stage** (ADR 0134 §2), one primary button on the stage strip:

| State | Action | Rendered for |
|---|---|---|
| install unfinished | *Finish installing* (existing phase-b/38 control) | admin; others: "An admin needs to finish installing" |
| never set up | *Set up* (hosted) / the local command (local) — existing handlers | admin; others: "An admin needs to set this up" |
| queued / running | none — live progress | everyone |
| failed | *Re-scan* | admin |
| Drafted, required questions unanswered or `auto` proposals unconfirmed | *Review profile answers* (N to confirm, M unanswered) | everyone |
| Drafted, answers complete, a `profile_ratification` pending | *Sign the profile* → the Inbox filtered to it | everyone (the Inbox decides who may approve) |
| Drafted, profile signed, a baseline row `observed` with no open `section_ratification` | *Ask for sign-off* | everyone |
| Drafted, all sign-offs open | none — "Waiting for sign-off by …" naming each assignee | everyone |
| Confirmed | none; stale badge's *Re-sign* opens a sign-off request | everyone |

**VD5 — Answering and confirming a profile question.** An inline form per question on Product, posting
`POST /api/profile/answers` with `produced_by: "interview"` (the existing value for a person's answer) (value, or `unknown: true` for "I don't know").
An `auto` answer renders as "Suggested: *value*" with **Confirm** (posts the same value as `interview`) and
**Change**. The form is built from the ontology at the profile's `ontology_version` (phase-b/39 VD10).

**VD6 — Configuration-writing answers are admin-only on the server.** In `ingest_profile_answer`, **before
storing**, a non-`auto`, non-`unknown` answer to a field with `writes_through_to == "org_runtime_config"`
requires `updated_by` to be an org admin, else `PermissionError` → the route answers **403**. The route
always passes `identity.user_id` as `updated_by` (it does today). `updated_by is None` means a server job
(the hosted in-process path, ADR 0131 — started only by an admin's *Set up*) and is not gated.
The SPA renders those questions read-only for members with "An admin answers this one."

**VD7 — Architecture sign-off assignment.** In `api_open_section_ratification`, for every persona that is
not an org-scoped slot, `assigned_to` is resolved with the existing `_resolve_org_persona_assignee` (no
slot → earliest admin). `sre_ops` is unchanged. No column is added; the Inbox and Product label a
sign-off as **"signing as substitute for <persona label>"** whenever its `persona` is not in
`ALLOWED_ORG_PERSONAS`. `_require_section_ratification_approver` is **unchanged** — any member may still
sign a non-`sre_ops` section; the assignment decides whose queue it appears in, not who may sign.

**VD8 — Product import from Product, admin-only.** `api_import_product` requires org admin (403
otherwise). Product renders **Import your product** for admins once the `repositories` answer exists.
A conflict response renders one row per `block_key` with the four server actions in plain words —
*Keep what's there* (`keep_existing`), *Use the new one* (`take_proposed`), *Combine them* (`merge`),
*Keep both as separate parts* (`new_block`, with a name field for `target_block_key`) — and **Continue**
re-posts with `resolutions`. The request stays synchronous (existing behaviour).

**VD9 — Questionnaire v1 → v2 by one Alembic data migration.** `UPDATE product_profiles SET
ontology_version = 2 WHERE ontology_version = 1`, both backends, with a **no-op downgrade** (which rows were v1 is
not recorded; the docstring says so). No answer rows change. After it, `_maybe_open_profile_ratification_gates` is **not** re-run
by the migration; a category newly complete under v2 opens its gate on the next answer, as today.

**VD10 — Blocks and seams, read-only.** Once `GET …/blocks` returns ≥ 1 row, Product shows "Parts of
your product" (block key, name, repos) and "Connections between parts" (seam key, provider, consumer
count). No edit control. Hidden entirely when empty.

**VD11 — Not built, said once.** Under the architecture description: "Other sections are not drafted
automatically yet." No mirror, wiki, or sections 02/04–11 card (phase-b/39 Review Note 4 stands).

**VD12 — Words.** Stage names as in VD1; "Hand-offs", "Feature", "Architecture description",
"draft/signed" as phase-b/39 VD6. Display strings only.

---

## Start here

| Session | Task files | Why grouped | Migration |
|---|---|---|---|
| **A — honest server state** | `tasks/01`, `tasks/02`, `tasks/03` | All backend: state written at the source, the one data migration, the three permission/assignment changes. The SPA sessions read what this one makes true. | **one** — `tasks/02` (next free Alembic number after `0051`) |
| **B — the stage strip and profile answers** | `tasks/04`, `tasks/05` | The strip's Drafted action opens the answer form; neither is verifiable without the other. | none |
| **C — sign-offs, import, and the docs** | `tasks/06` | Sign-off requests, import + conflicts, blocks/seams, the honesty line, help pages and map rows. | none |

**Test baseline:** `669 passed, 12 skipped` (pytest, `frontend-ux.md` 2026-09-15, with `config/local.json`
present). Frontend: record `npx vitest run` before the first edit. Verify each task's Evaluation Criteria
in full before the next task in the session starts.

---

## Review Notes

1. **Never present vision-only artifacts as built.** No card for the documentation mirror, wiki, or
   architecture sections 02/04–11; blocks/seams only when rows exist. A stage is never shown done from
   an `auto` answer, an `observed` section, or an *opened* (not approved) sign-off.
2. **Only humans ratify.** Nothing on Product approves anything. *Ask for sign-off* opens a request;
   *Confirm* on a suggested answer posts a human answer, it does not approve a `profile_ratification`.
   A diff that calls `approveApproval` from `Product.tsx` has overshot. Staleness is a badge, never a
   block and never a stage regression.
3. **Do not break phase-b/38.** The install return banner, *Finish installing*, `LocalTokenMint` and the
   local command render exactly as before; the strip reuses those controls, it does not re-implement them.
4. **Do not break U1.** The architecture description is read once from the product route (phase-b/39
   Review Note 6); the repo row keeps *Needed* vs *Extras*; the rework tracker stays hidden when empty.
5. **VD2's `queued` must not fool the orphan cleanup.** `fail_orphaned_jobs` rewrites checklists still
   `running`; a checklist left `queued` by a job that was also orphaned must end `failed` too — extend
   the same pass (both backends), do not add a second one.
6. **VD6 must not break the interview.** The hosted worker stores in-process with no `updated_by`
   (not gated). A local interview posts through the route with the PAT of the person running it — if that
   person is not an admin, a config-writing answer now 403s. `report_answer` already treats a failed post
   as not saved and the interview continues; confirm that by reading `cli/onboard.py` `report_answer` and
   its HTTP branch, and that a 403 is not spooled for retry (a retry would 403 forever).
7. **VD7 changes who sees a sign-off, not who may sign.** `_require_section_ratification_approver`
   stays byte-for-byte unchanged (`git diff` on that function empty).
8. **Import is synchronous on a real clone.** If a live import against a real repo exceeds the request
   timeout, stop and record it — do not move it to a job in this spec.
9. **One migration, session A only.** Sessions B and C add no migration and no API field.
10. **Existing tests may assert old behaviour** (import open to members; sign-off `assigned_to` null).
    Updating such an assertion is required and must be named in the log; adding tests needs the user's
    yes (K7).
